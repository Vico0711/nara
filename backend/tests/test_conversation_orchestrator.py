import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import app.conversation_orchestrator as orchestrator_module
from app.conversation_orchestrator import ConversationOrchestrator
from app.ollama_client import OllamaToolCall, OllamaTurn
from app.schemas import ConversationMessage
from app.tools.runtime import (
    ToolRunResult,
    ToolRunStatus,
    VerificationResult,
)


TOOL_NAME = "system.inspect_status"


class FakeOllamaClient:
    def __init__(
        self,
        turns: list[OllamaTurn],
    ) -> None:
        self._turns = list(turns)
        self.calls: list[dict[str, Any]] = []

    async def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> OllamaTurn:
        self.calls.append(
            {
                "messages": messages,
                "tools": tools,
            }
        )

        return self._turns.pop(0)


class FakeToolRuntime:
    def __init__(
        self,
        result: ToolRunResult | None = None,
    ) -> None:
        self._result = result
        self.proposals = []

    async def run(self, proposal):
        self.proposals.append(proposal)

        if self._result is None:
            raise AssertionError(
                "El runtime no debía ejecutarse"
            )

        return self._result


def build_turn(
    content: str,
    duration_ms: int,
    tool_calls: tuple[OllamaToolCall, ...] = (),
) -> OllamaTurn:
    assistant_message: dict[str, Any] = {
        "role": "assistant",
        "content": content,
    }

    if tool_calls:
        assistant_message["tool_calls"] = [
            {
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": call.arguments,
                },
            }
            for call in tool_calls
        ]

    return OllamaTurn(
        content=content,
        model="llama3.1:latest",
        duration_ms=duration_ms,
        assistant_message=assistant_message,
        tool_calls=tool_calls,
    )


def build_tool_result(
    status: ToolRunStatus = ToolRunStatus.SUCCESS,
) -> ToolRunResult:
    now = datetime.now(timezone.utc)
    successful = status == ToolRunStatus.SUCCESS

    return ToolRunResult(
        request_id=uuid4(),
        tool_name=TOOL_NAME,
        status=status,
        summary=(
            "La herramienta terminó correctamente."
            if successful
            else "La herramienta no pudo terminar."
        ),
        data=(
            {
                "core_online": True,
                "ollama_online": True,
                "database_online": True,
            }
            if successful
            else None
        ),
        verification=(
            VerificationResult(
                passed=True,
                summary="El resultado fue comprobado.",
                evidence={"verified": True},
            )
            if successful
            else None
        ),
        started_at=now,
        completed_at=now,
    )


def build_message(
    content: str,
) -> list[ConversationMessage]:
    return [
        ConversationMessage(
            role="user",
            content=content,
        )
    ]


def test_normal_conversation_does_not_receive_tools(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient(
        [
            build_turn(
                content="Una variable almacena un valor.",
                duration_ms=10,
            )
        ]
    )
    fake_runtime = FakeToolRuntime()

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "tool_runtime",
        fake_runtime,
    )

    result = asyncio.run(
        ConversationOrchestrator().chat(
            build_message(
                "Explícame qué es una variable."
            )
        )
    )

    assert result.reply == "Una variable almacena un valor."
    assert result.tool_activity is None
    assert fake_ollama.calls[0]["tools"] is None
    assert fake_runtime.proposals == []


def test_executes_and_returns_verified_tool_result(
    monkeypatch,
) -> None:
    tool_call = OllamaToolCall(
        name=TOOL_NAME,
        arguments={},
    )

    fake_ollama = FakeOllamaClient(
        [
            build_turn(
                content="",
                duration_ms=5,
                tool_calls=(tool_call,),
            ),
            build_turn(
                content="Todos los componentes están disponibles.",
                duration_ms=7,
            ),
        ]
    )
    fake_runtime = FakeToolRuntime(
        build_tool_result()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "tool_runtime",
        fake_runtime,
    )

    result = asyncio.run(
        ConversationOrchestrator().chat(
            build_message(
                "Consulta el estado actual de tus componentes."
            )
        )
    )

    assert result.reply == (
        "Todos los componentes están disponibles."
    )
    assert result.duration_ms == 12
    assert result.tool_activity is not None
    assert result.tool_activity.status == "success"
    assert result.tool_activity.verified is True

    assert len(fake_runtime.proposals) == 1
    assert fake_runtime.proposals[0].requested_by == "model"
    assert fake_runtime.proposals[0].tool_name == TOOL_NAME

    assert len(fake_ollama.calls) == 2
    assert (
        fake_ollama.calls[0]["tools"][0]["function"]["name"]
        == TOOL_NAME
    )
    assert fake_ollama.calls[1]["tools"] is None
    assert (
        fake_ollama.calls[1]["messages"][-1]["role"]
        == "tool"
    )


def test_blocks_tool_not_selected_by_router(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient(
        [
            build_turn(
                content="",
                duration_ms=5,
                tool_calls=(
                    OllamaToolCall(
                        name=TOOL_NAME,
                        arguments={},
                    ),
                ),
            )
        ]
    )
    fake_runtime = FakeToolRuntime()

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "tool_runtime",
        fake_runtime,
    )

    result = asyncio.run(
        ConversationOrchestrator().chat(
            build_message(
                "Explícame qué es una variable."
            )
        )
    )

    assert "no correspondía" in result.reply
    assert result.tool_activity is None
    assert fake_runtime.proposals == []


def test_does_not_send_failed_result_back_to_model(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient(
        [
            build_turn(
                content="",
                duration_ms=5,
                tool_calls=(
                    OllamaToolCall(
                        name=TOOL_NAME,
                        arguments={},
                    ),
                ),
            )
        ]
    )
    fake_runtime = FakeToolRuntime(
        build_tool_result(
            ToolRunStatus.FAILURE
        )
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "tool_runtime",
        fake_runtime,
    )

    result = asyncio.run(
        ConversationOrchestrator().chat(
            build_message(
                "Consulta el estado actual de tus componentes."
            )
        )
    )

    assert "No pude completar" in result.reply
    assert result.tool_activity is not None
    assert result.tool_activity.status == "failure"
    assert result.tool_activity.verified is False
    assert len(fake_ollama.calls) == 1