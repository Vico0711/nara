from dataclasses import dataclass
from typing import Any

import httpx

from .config import SYSTEM_PROMPT, settings
from .schemas import (
    ChatResponse,
    ConversationMessage,
    OllamaStatusResponse,
)


class OllamaError(Exception):
    """Error controlado al comunicarse con Ollama."""


class OllamaTimeoutError(OllamaError):
    """Ollama tardó demasiado en responder."""


@dataclass(frozen=True)
class OllamaToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class OllamaTurn:
    content: str
    model: str
    duration_ms: int | None
    assistant_message: dict[str, Any]
    tool_calls: tuple[OllamaToolCall, ...]


class OllamaClient:
    async def get_status(self) -> OllamaStatusResponse:
        try:
            async with httpx.AsyncClient(
                base_url=settings.ollama_base_url,
                timeout=settings.status_timeout_seconds,
                trust_env=False,
            ) as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
        except (
            httpx.ConnectError,
            httpx.HTTPStatusError,
            httpx.TimeoutException,
        ):
            return OllamaStatusResponse(
                service="ollama",
                online=False,
                model=settings.ollama_model,
                model_available=False,
            )

        try:
            data: Any = response.json()
        except ValueError:
            return OllamaStatusResponse(
                service="ollama",
                online=False,
                model=settings.ollama_model,
                model_available=False,
            )

        if not isinstance(data, dict):
            return OllamaStatusResponse(
                service="ollama",
                online=False,
                model=settings.ollama_model,
                model_available=False,
            )

        models = data.get("models", [])

        model_available = any(
            isinstance(model, dict)
            and (
                model.get("name") == settings.ollama_model
                or model.get("model") == settings.ollama_model
            )
            for model in models
        )

        return OllamaStatusResponse(
            service="ollama",
            online=True,
            model=settings.ollama_model,
            model_available=model_available,
        )

    async def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> OllamaTurn:
        payload: dict[str, Any] = {
            "model": settings.ollama_model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                *messages,
            ],
            "stream": False,
            "keep_alive": "2m",
            "options": {
                "temperature": 0.6,
                "num_ctx": 4096,
                "num_predict": 512,
            },
        }

        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(
                base_url=settings.ollama_base_url,
                timeout=settings.chat_timeout_seconds,
                trust_env=False,
            ) as client:
                response = await client.post(
                    "/api/chat",
                    json=payload,
                )
                response.raise_for_status()
        except httpx.TimeoutException as error:
            raise OllamaTimeoutError(
                "Ollama tardó demasiado en responder"
            ) from error
        except (
            httpx.ConnectError,
            httpx.HTTPStatusError,
        ) as error:
            raise OllamaError(
                "No fue posible obtener una respuesta de Ollama"
            ) from error

        try:
            data: Any = response.json()
        except ValueError as error:
            raise OllamaError(
                "Ollama devolvió una respuesta no válida"
            ) from error

        if not isinstance(data, dict):
            raise OllamaError(
                "Ollama devolvió una respuesta no válida"
            )

        response_message = data.get("message")

        if not isinstance(response_message, dict):
            raise OllamaError(
                "Ollama devolvió una respuesta no válida"
            )

        content = response_message.get("content", "")

        if not isinstance(content, str):
            raise OllamaError(
                "Ollama devolvió contenido no válido"
            )

        raw_tool_calls = response_message.get("tool_calls", [])

        if raw_tool_calls is None:
            raw_tool_calls = []

        if not isinstance(raw_tool_calls, list):
            raise OllamaError(
                "Ollama devolvió herramientas no válidas"
            )

        tool_calls: list[OllamaToolCall] = []

        for raw_call in raw_tool_calls:
            if not isinstance(raw_call, dict):
                raise OllamaError(
                    "Ollama propuso una herramienta no válida"
                )

            function = raw_call.get("function")

            if not isinstance(function, dict):
                raise OllamaError(
                    "Ollama propuso una herramienta no válida"
                )

            name = function.get("name")
            arguments = function.get("arguments", {})

            if (
                not isinstance(name, str)
                or not isinstance(arguments, dict)
            ):
                raise OllamaError(
                    "Ollama propuso una herramienta no válida"
                )

            tool_calls.append(
                OllamaToolCall(
                    name=name,
                    arguments=arguments,
                )
            )

        stripped_content = content.strip()

        if not stripped_content and not tool_calls:
            raise OllamaError(
                "Ollama devolvió una respuesta vacía"
            )

        assistant_message: dict[str, Any] = {
            "role": "assistant",
            "content": stripped_content,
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

        total_duration = data.get("total_duration")
        duration_ms = (
            round(total_duration / 1_000_000)
            if isinstance(total_duration, int)
            else None
        )

        return OllamaTurn(
            content=stripped_content,
            model=str(
                data.get("model", settings.ollama_model)
            ),
            duration_ms=duration_ms,
            assistant_message=assistant_message,
            tool_calls=tuple(tool_calls),
        )

    async def chat(
        self,
        messages: list[ConversationMessage],
    ) -> ChatResponse:
        turn = await self.generate(
            [
                {
                    "role": message.role,
                    "content": message.content,
                }
                for message in messages
            ]
        )

        if not turn.content:
            raise OllamaError(
                "Ollama no generó una respuesta conversacional"
            )

        return ChatResponse(
            reply=turn.content,
            model=turn.model,
            duration_ms=turn.duration_ms,
        )


ollama_client = OllamaClient()