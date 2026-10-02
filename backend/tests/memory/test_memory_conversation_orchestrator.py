import asyncio
from datetime import datetime, timedelta, timezone

import app.conversation_orchestrator as orchestrator_module

from app.memory.conversation_context import (
    MemoryConversationContext,
)
from app.ollama_client import (
    OllamaToolCall,
    OllamaTurn,
)
from app.schemas import ConversationMessage
from app.tools.runtime import (
    ToolRunResult,
    ToolRunStatus,
)


class FakeOllamaClient:
    def __init__(
        self,
        tool_calls: tuple[
            OllamaToolCall,
            ...,
        ] = (),
    ) -> None:
        self._tool_calls = tool_calls
        self.calls: list[
            dict[str, object]
        ] = []

    async def generate(
        self,
        messages,
        *,
        tools=None,
    ) -> OllamaTurn:
        self.calls.append(
            {
                "messages": [
                    dict(message)
                    for message in messages
                ],
                "tools": tools,
            }
        )

        content = (
            ""
            if self._tool_calls
            else "Respuesta conversacional."
        )

        return OllamaTurn(
            content=content,
            model="llama-test",
            duration_ms=5,
            assistant_message={
                "role": "assistant",
                "content": content,
            },
            tool_calls=self._tool_calls,
        )


class FakeMemoryContextService:
    def __init__(
        self,
        context: MemoryConversationContext,
    ) -> None:
        self._context = context
        self.calls: list[
            dict[str, object]
        ] = []

    async def build(
        self,
        query: str,
        *,
        project_id=None,
    ) -> MemoryConversationContext:
        self.calls.append(
            {
                "query": query,
                "project_context_id": project_id,
            }
        )

        return self._context

class FakeToolRuntime:
    def __init__(self) -> None:
        self.calls = []

    async def run(
        self,
        proposal,
    ) -> ToolRunResult:
        self.calls.append(proposal)

        now = datetime.now(timezone.utc)

        return ToolRunResult(
            request_id=proposal.request_id,
            tool_name=proposal.tool_name,
            status=(
                ToolRunStatus.CONFIRMATION_REQUIRED
            ),
            summary=(
                "La memoria necesita confirmación."
            ),
            confirmation_expires_at=(
                now + timedelta(seconds=120)
            ),
            started_at=now,
            completed_at=now,
        )

def available_context() -> (
    MemoryConversationContext
):
    return MemoryConversationContext(
        status="available",
        content="CONTEXTO DE MEMORIA DE PRUEBA",
        results=(),
        detail=None,
    )


def empty_context() -> MemoryConversationContext:
    return MemoryConversationContext(
        status="empty",
        content=None,
        results=(),
        detail=None,
    )


def unavailable_context() -> (
    MemoryConversationContext
):
    return MemoryConversationContext(
        status="unavailable",
        content=None,
        results=(),
        detail=(
            "Memoria temporalmente no disponible."
        ),
    )


def build_messages(
    content: str,
) -> list[ConversationMessage]:
    return [
        ConversationMessage(
            role="user",
            content=content,
        )
    ]


def test_adds_memory_context_to_normal_conversation(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        available_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "¿Qué interfaz prefiero?"
            )
        )
    )

    assert response.reply == (
        "Respuesta conversacional."
    )

    assert fake_memory.calls == [
        {
            "query": "¿Qué interfaz prefiero?",
            "project_context_id": None,
        }
    ]

    assert len(fake_ollama.calls) == 1

    sent_messages = fake_ollama.calls[0][
        "messages"
    ]

    assert sent_messages == [
        {
            "role": "system",
            "content": (
                "CONTEXTO DE MEMORIA DE PRUEBA"
            ),
        },
        {
            "role": "user",
            "content": (
                "¿Qué interfaz prefiero?"
            ),
        },
    ]


def test_preserves_conversation_without_memories(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        empty_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages("Hola, NARA.")
        )
    )

    assert response.reply == (
        "Respuesta conversacional."
    )
    assert len(fake_memory.calls) == 1

    assert fake_ollama.calls[0][
        "messages"
    ] == [
        {
            "role": "user",
            "content": "Hola, NARA.",
        }
    ]


def test_preserves_conversation_when_memory_is_unavailable(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        unavailable_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "Explícame una idea."
            )
        )
    )

    assert response.reply == (
        "Respuesta conversacional."
    )
    assert len(fake_memory.calls) == 1

    assert fake_ollama.calls[0][
        "messages"
    ] == [
        {
            "role": "user",
            "content": "Explícame una idea.",
        }
    ]


def test_does_not_retrieve_memory_for_persistence_request(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        available_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "Recuerda que mi color favorito "
                "es azul."
            )
        )
    )

    assert fake_memory.calls == []
    assert len(fake_ollama.calls) == 1
    assert (
        "guardar una memoria"
        in response.reply
    )
    assert (
        "No guardé ninguna información"
        in response.reply
    )


def test_prepares_exact_memory_for_confirmation(
    monkeypatch,
) -> None:
    tool_call = OllamaToolCall(
        name=(
            orchestrator_module
            .MEMORY_REMEMBER_TOOL_NAME
        ),
        arguments={
            "memory_type": "semantic",
            "summary": "Resumen inventado",
            "content": "Contenido inventado",
            "sensitivity": "standard",
            "topic": "  Preferencias  ",
            "unexpected": "ignored",
        },
    )

    fake_ollama = FakeOllamaClient(
        tool_calls=(tool_call,)
    )
    fake_memory = FakeMemoryContextService(
        available_context()
    )
    fake_runtime = FakeToolRuntime()

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "tool_runtime",
        fake_runtime,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "Recuerda que mi color favorito "
                "es azul."
            )
        )
    )

    assert fake_memory.calls == []
    assert len(fake_runtime.calls) == 1

    proposal = fake_runtime.calls[0]

    assert proposal.tool_name == (
        orchestrator_module
        .MEMORY_REMEMBER_TOOL_NAME
    )
    assert proposal.arguments == {
        "memory_type": "semantic",
        "summary": (
            "mi color favorito es azul."
        ),
        "content": (
            "mi color favorito es azul."
        ),
        "sensitivity": "standard",
        "topic": "Preferencias",
    }

    assert response.tool_activity is not None
    assert response.tool_activity.status == (
        "confirmation_required"
    )
    assert (
        "necesita tu confirmación"
        in response.reply
    )
    assert (
        "mi color favorito es azul."
        in response.reply
    )
    assert "Contenido inventado" not in response.reply
    assert "Resumen inventado" not in response.reply


def test_does_not_retrieve_memory_for_tool_request(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        available_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "select_tool_names",
        lambda messages: (
            orchestrator_module
            .NOTE_LIST_TOOL_NAME,
        ),
    )
    monkeypatch.setattr(
        orchestrator_module,
        "_available_ollama_tools",
        lambda tool_names: [],
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "Muéstrame mis notas."
            )
        )
    )

    assert fake_memory.calls == []
    assert len(fake_ollama.calls) == 1
    assert (
        "consultar las notas"
        in response.reply
    )


def test_does_not_retrieve_memory_for_rest_request(
    monkeypatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_memory = FakeMemoryContextService(
        available_context()
    )

    monkeypatch.setattr(
        orchestrator_module,
        "ollama_client",
        fake_ollama,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "memory_conversation_context_service",
        fake_memory,
    )

    response = asyncio.run(
        orchestrator_module
        .ConversationOrchestrator()
        .chat(
            build_messages(
                "NARA, entra en reposo."
            )
        )
    )

    assert response.lifecycle_action == (
        "enter_rest"
    )
    assert fake_memory.calls == []
    assert fake_ollama.calls == []