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
        except (httpx.ConnectError, httpx.HTTPStatusError, httpx.TimeoutException):
            return OllamaStatusResponse(
                service="ollama",
                online=False,
                model=settings.ollama_model,
                model_available=False,
            )

        data: dict[str, Any] = response.json()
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

    async def chat(
            self,
            messages: list[ConversationMessage],
        ) -> ChatResponse:
        payload = {
            "model": settings.ollama_model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                *[
                    {
                        "role": message.role,
                        "content": message.content,
                    }
                    for message in messages
                ],
            ],
            "stream": False,
            "keep_alive": "2m",
            "options": {
                "temperature": 0.6,
                "num_ctx": 4096,
                "num_predict": 512,
            },
        }

        try:
            async with httpx.AsyncClient(
                base_url=settings.ollama_base_url,
                timeout=settings.chat_timeout_seconds,
                trust_env=False,
            ) as client:
                response = await client.post("/api/chat", json=payload)
                response.raise_for_status()
        except httpx.TimeoutException as error:
            raise OllamaTimeoutError(
                "Ollama tardó demasiado en responder"
            ) from error
        except (httpx.ConnectError, httpx.HTTPStatusError) as error:
            raise OllamaError(
                "No fue posible obtener una respuesta de Ollama"
            ) from error

        data: dict[str, Any] = response.json()
        response_message = data.get("message", {})

        if not isinstance(response_message, dict):
            raise OllamaError("Ollama devolvió una respuesta no válida")

        content = response_message.get("content")

        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama devolvió una respuesta vacía")

        total_duration = data.get("total_duration")
        duration_ms = (
            round(total_duration / 1_000_000)
            if isinstance(total_duration, int)
            else None
        )

        return ChatResponse(
            reply=content.strip(),
            model=str(data.get("model", settings.ollama_model)),
            duration_ms=duration_ms,
        )


ollama_client = OllamaClient()