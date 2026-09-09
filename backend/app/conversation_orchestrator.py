import json
from datetime import datetime, timezone

from pydantic import ValidationError

from .ollama_client import OllamaError, OllamaTurn, ollama_client
from .schemas import (
    ChatResponse,
    ChatToolActivity,
    ConversationMessage,
)
from .tools.contracts import (
    ToolAvailability,
    ToolCallProposal,
)
from .tools.registry import tool_registry
from .tools.runtime import (
    ToolRunResult,
    ToolRunStatus,
    tool_runtime,
)

from .tool_intent_router import select_tool_names


MAX_TOOL_CALLS_PER_MESSAGE = 1


def _available_ollama_tools(
    tool_names: tuple[str, ...],
) -> list[dict]:
    selected_names = set(tool_names)

    return [
        {
            "type": "function",
            "function": {
                "name": contract.name,
                "description": contract.description,
                "parameters": contract.input_schema,
            },
        }
        for contract in tool_registry.list_contracts()
        if (
            contract.availability == ToolAvailability.AVAILABLE
            and contract.name in selected_names
        )
    ]


def _combine_durations(
    *turns: OllamaTurn,
) -> int | None:
    durations = [
        turn.duration_ms
        for turn in turns
        if turn.duration_ms is not None
    ]

    return sum(durations) if durations else None


def _tool_activity(
    result: ToolRunResult,
) -> ChatToolActivity:
    verification = result.verification

    return ChatToolActivity(
        tool_name=result.tool_name,
        status=result.status.value,
        verified=(
            verification.passed
            if verification is not None
            else False
        ),
        summary=(
            verification.summary
            if verification is not None
            else result.summary
        ),
    )


class ConversationOrchestrator:
    async def chat(
        self,
        messages: list[ConversationMessage],
    ) -> ChatResponse:
        conversation = [
            {
                "role": message.role,
                "content": message.content,
            }
            for message in messages
        ]
        
        selected_tool_names = select_tool_names(messages)
        selected_tools = _available_ollama_tools(
            selected_tool_names
        )

        first_turn = await ollama_client.generate(
            conversation,
            tools=selected_tools or None,
        )

        if not first_turn.tool_calls:
            if selected_tool_names:
                return ChatResponse(
                    reply=(
                        "Identifiqué que solicitaste una comprobación, "
                        "pero no pude iniciar la herramienta de forma "
                        "segura. No asumiré el estado de los componentes."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            if not first_turn.content:
                raise OllamaError(
                    "Ollama no generó una respuesta conversacional"
                )

            return ChatResponse(
                reply=first_turn.content,
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            len(first_turn.tool_calls)
            > MAX_TOOL_CALLS_PER_MESSAGE
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la solicitud porque se propuso más "
                    "de una operación al mismo tiempo. Por ahora "
                    "solo puedo procesar una herramienta por mensaje."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        call = first_turn.tool_calls[0]
        
        if call.name not in selected_tool_names:
            return ChatResponse(
                reply=(
                    "No ejecuté la operación porque no correspondía "
                    "con la solicitud realizada."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        try:
            proposal = ToolCallProposal(
                tool_name=call.name,
                arguments=call.arguments,
                requested_by="model",
                created_at=datetime.now(timezone.utc),
            )
        except ValidationError:
            return ChatResponse(
                reply=(
                    "No ejecuté la operación porque la propuesta "
                    "generada no tenía un formato seguro."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        result = await tool_runtime.run(proposal)
        activity = _tool_activity(result)

        if (
            result.status != ToolRunStatus.SUCCESS
            or result.data is None
            or result.verification is None
            or not result.verification.passed
        ):
            return ChatResponse(
                reply=(
                    "No pude completar la consulta solicitada. "
                    f"{result.summary}"
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        verified_result = {
            "tool_name": result.tool_name,
            "status": result.status.value,
            "data": result.data,
            "verification": {
                "passed": result.verification.passed,
                "summary": result.verification.summary,
            },
        }

        final_turn = await ollama_client.generate(
            [
                *conversation,
                first_turn.assistant_message,
                {
                    "role": "tool",
                    "tool_name": call.name,
                    "content": json.dumps(
                        verified_result,
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                },
            ]
        )

        if final_turn.tool_calls or not final_turn.content:
            raise OllamaError(
                "Ollama no generó una respuesta final válida"
            )

        return ChatResponse(
            reply=final_turn.content,
            model=final_turn.model,
            duration_ms=_combine_durations(
                first_turn,
                final_turn,
            ),
            tool_activity=activity,
        )


conversation_orchestrator = ConversationOrchestrator()