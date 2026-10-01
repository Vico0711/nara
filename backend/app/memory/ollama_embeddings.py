import math
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import settings
from ..ollama_client import OllamaError


MAX_EMBEDDING_BATCH_SIZE = 64
MAX_EMBEDDING_INPUT_LENGTH = 12000
MAX_EMBEDDING_DIMENSIONS = 8192


class OllamaEmbeddingError(OllamaError):
    """Error controlado al generar embeddings."""


class OllamaEmbeddingTimeoutError(
    OllamaEmbeddingError
):
    """Ollama tardó demasiado al generar embeddings."""


@dataclass(frozen=True, slots=True)
class OllamaEmbeddingBatch:
    model: str
    vectors: tuple[tuple[float, ...], ...]
    dimensions: int
    duration_ms: int | None


class OllamaEmbeddingClient:
    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        transport:
            httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = (
            settings.ollama_base_url
            if base_url is None
            else base_url
        )

        self._model = (
            settings.ollama_embedding_model
            if model is None
            else model
        )

        self._timeout_seconds = (
            settings.embedding_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )

        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    def _normalize_inputs(
        self,
        texts: Collection[str],
    ) -> tuple[str, ...]:
        if isinstance(texts, str):
            raise ValueError(
                "texts debe ser una colección "
                "de textos."
            )

        normalized_texts = tuple(texts)

        if not (
            1
            <= len(normalized_texts)
            <= MAX_EMBEDDING_BATCH_SIZE
        ):
            raise ValueError(
                "La cantidad de textos debe estar "
                "entre 1 y 64."
            )

        validated_texts: list[str] = []

        for text in normalized_texts:
            if not isinstance(text, str):
                raise ValueError(
                    "Cada entrada debe ser texto."
                )

            normalized_text = text.strip()

            if not (
                1
                <= len(normalized_text)
                <= MAX_EMBEDDING_INPUT_LENGTH
            ):
                raise ValueError(
                    "Cada texto debe tener entre "
                    "1 y 12000 caracteres."
                )

            validated_texts.append(
                normalized_text
            )

        return tuple(validated_texts)

    def _parse_response(
        self,
        data: Any,
        *,
        expected_count: int,
    ) -> OllamaEmbeddingBatch:
        if not isinstance(data, dict):
            raise OllamaEmbeddingError(
                "Ollama devolvió una respuesta de "
                "embeddings no válida."
            )

        response_model = data.get("model")

        if (
            not isinstance(response_model, str)
            or not response_model.strip()
        ):
            raise OllamaEmbeddingError(
                "Ollama no identificó el modelo "
                "de embeddings utilizado."
            )

        raw_embeddings = data.get("embeddings")

        if not isinstance(raw_embeddings, list):
            raise OllamaEmbeddingError(
                "Ollama devolvió embeddings "
                "no válidos."
            )

        if len(raw_embeddings) != expected_count:
            raise OllamaEmbeddingError(
                "Ollama devolvió una cantidad "
                "inesperada de embeddings."
            )

        vectors: list[tuple[float, ...]] = []
        expected_dimensions: int | None = None

        for raw_vector in raw_embeddings:
            if (
                not isinstance(raw_vector, list)
                or not raw_vector
            ):
                raise OllamaEmbeddingError(
                    "Ollama devolvió un vector "
                    "de embeddings no válido."
                )

            if (
                len(raw_vector)
                > MAX_EMBEDDING_DIMENSIONS
            ):
                raise OllamaEmbeddingError(
                    "El vector de embeddings supera "
                    "el límite admitido."
                )

            vector: list[float] = []

            for raw_value in raw_vector:
                if (
                    isinstance(raw_value, bool)
                    or not isinstance(
                        raw_value,
                        (int, float),
                    )
                ):
                    raise OllamaEmbeddingError(
                        "Ollama devolvió valores "
                        "vectoriales no válidos."
                    )

                value = float(raw_value)

                if not math.isfinite(value):
                    raise OllamaEmbeddingError(
                        "Ollama devolvió valores "
                        "vectoriales no finitos."
                    )

                vector.append(value)

            if expected_dimensions is None:
                expected_dimensions = len(vector)
            elif len(vector) != expected_dimensions:
                raise OllamaEmbeddingError(
                    "Los embeddings devueltos tienen "
                    "dimensiones diferentes."
                )

            vectors.append(tuple(vector))

        if expected_dimensions is None:
            raise OllamaEmbeddingError(
                "Ollama no devolvió embeddings."
            )

        total_duration = data.get(
            "total_duration"
        )

        duration_ms = (
            round(total_duration / 1_000_000)
            if (
                isinstance(total_duration, int)
                and not isinstance(
                    total_duration,
                    bool,
                )
                and total_duration >= 0
            )
            else None
        )

        return OllamaEmbeddingBatch(
            model=response_model.strip(),
            vectors=tuple(vectors),
            dimensions=expected_dimensions,
            duration_ms=duration_ms,
        )

    async def embed_texts(
        self,
        texts: Collection[str],
    ) -> OllamaEmbeddingBatch:
        normalized_texts = self._normalize_inputs(
            texts
        )

        payload = {
            "model": self._model,
            "input": list(normalized_texts),
            "truncate": False,
            "keep_alive": "30s",
        }

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout_seconds,
                trust_env=False,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    "/api/embed",
                    json=payload,
                )

                response.raise_for_status()
        except httpx.TimeoutException as error:
            raise OllamaEmbeddingTimeoutError(
                "Ollama tardó demasiado en generar "
                "los embeddings."
            ) from error
        except (
            httpx.ConnectError,
            httpx.HTTPStatusError,
        ) as error:
            raise OllamaEmbeddingError(
                "No fue posible generar embeddings "
                "mediante Ollama."
            ) from error

        try:
            data: Any = response.json()
        except ValueError as error:
            raise OllamaEmbeddingError(
                "Ollama devolvió una respuesta de "
                "embeddings no válida."
            ) from error

        return self._parse_response(
            data,
            expected_count=len(normalized_texts),
        )

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        batch = await self.embed_texts((text,))
        return batch.vectors[0]


ollama_embedding_client = OllamaEmbeddingClient()