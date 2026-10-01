import math

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from .context import list_contextual_memory_records
from .embedding_store import (
    get_memory_embeddings_for_versions,
)
from .models import (
    MemoryRecord,
    MemoryRetrievalResult,
)
from .ollama_embeddings import (
    OllamaEmbeddingError,
    ollama_embedding_client,
)
from .retrieval import retrieve_relevant_memories


@dataclass(frozen=True, slots=True)
class MemoryRetrievalRequest:
    query: str
    project_context_id: str | None
    memory_types: Collection[str]
    minimum_confidence: float
    limit: int


class MemoryRetrievalProvider(Protocol):
    @property
    def name(self) -> str:
        ...

    async def retrieve(
        self,
        request: MemoryRetrievalRequest,
    ) -> list[MemoryRetrievalResult]:
        ...


class QueryEmbeddingClient(Protocol):
    @property
    def model(self) -> str:
        ...

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        ...


class DeterministicMemoryRetrievalProvider:
    @property
    def name(self) -> str:
        return "deterministic_lexical"

    async def retrieve(
        self,
        request: MemoryRetrievalRequest,
    ) -> list[MemoryRetrievalResult]:
        return retrieve_relevant_memories(
            request.query,
            project_context_id=(
                request.project_context_id
            ),
            memory_types=request.memory_types,
            minimum_confidence=(
                request.minimum_confidence
            ),
            limit=request.limit,
        )


class MemoryRetrievalService:
    def __init__(
        self,
        provider: MemoryRetrievalProvider,
    ) -> None:
        self._provider = provider

    @property
    def provider_name(self) -> str:
        return self._provider.name

    async def retrieve(
        self,
        query: str,
        *,
        project_context_id: str | None = None,
        memory_types: Collection[str] = (
            "semantic",
            "episodic",
        ),
        minimum_confidence: float = 0.0,
        limit: int = 5,
    ) -> list[MemoryRetrievalResult]:
        request = MemoryRetrievalRequest(
            query=query,
            project_context_id=project_context_id,
            memory_types=memory_types,
            minimum_confidence=minimum_confidence,
            limit=limit,
        )

        return await self._provider.retrieve(request)


def _cosine_similarity(
    first: tuple[float, ...],
    second: tuple[float, ...],
) -> float | None:
    if not first or not second:
        return None

    if len(first) != len(second):
        return None

    dot_product = sum(
        first_value * second_value
        for first_value, second_value in zip(
            first,
            second,
            strict=True,
        )
    )

    first_magnitude = math.sqrt(
        sum(value * value for value in first)
    )
    second_magnitude = math.sqrt(
        sum(value * value for value in second)
    )

    if first_magnitude == 0.0:
        return None

    if second_magnitude == 0.0:
        return None

    similarity = dot_product / (
        first_magnitude * second_magnitude
    )

    return max(
        -1.0,
        min(1.0, similarity),
    )


class HybridMemoryRetrievalProvider:
    def __init__(
        self,
        deterministic_provider: (
            DeterministicMemoryRetrievalProvider
        ),
        embedding_client: QueryEmbeddingClient,
        *,
        embedding_provider: str = "ollama",
        vector_weight: float = 0.65,
        minimum_vector_similarity: float = 0.2,
    ) -> None:
        if not 0.0 <= vector_weight <= 1.0:
            raise ValueError(
                "vector_weight debe estar entre 0 y 1."
            )

        if not (
            -1.0
            <= minimum_vector_similarity
            <= 1.0
        ):
            raise ValueError(
                "minimum_vector_similarity debe estar "
                "entre -1 y 1."
            )

        self._deterministic_provider = (
            deterministic_provider
        )
        self._embedding_client = embedding_client
        self._embedding_provider = embedding_provider
        self._vector_weight = vector_weight
        self._lexical_weight = 1.0 - vector_weight
        self._minimum_vector_similarity = (
            minimum_vector_similarity
        )

    @property
    def name(self) -> str:
        return "hybrid_vector_lexical"

    async def retrieve(
        self,
        request: MemoryRetrievalRequest,
    ) -> list[MemoryRetrievalResult]:
        lexical_results = await (
            self._deterministic_provider.retrieve(
                request
            )
        )

        candidates_by_id: dict[
            str,
            MemoryRecord,
        ] = {}

        for memory_type in request.memory_types:
            memories = list_contextual_memory_records(
                project_context_id=(
                    request.project_context_id
                ),
                memory_type=memory_type,
                active_only=True,
                include_expired=False,
                limit=100,
            )

            for memory in memories:
                if (
                    memory["confidence"]
                    < request.minimum_confidence
                ):
                    continue

                candidates_by_id[
                    memory["memory_id"]
                ] = memory

        if not candidates_by_id:
            return lexical_results

        version_references = [
            (
                memory["memory_id"],
                memory["current_version"],
            )
            for memory in candidates_by_id.values()
        ]

        embeddings = (
            get_memory_embeddings_for_versions(
                version_references,
                provider=self._embedding_provider,
                model=self._embedding_client.model,
            )
        )

        if not embeddings:
            return lexical_results

        try:
            query_vector = (
                await self._embedding_client.embed_text(
                    request.query
                )
            )
        except OllamaEmbeddingError:
            return lexical_results

        lexical_by_id = {
            result["memory"]["memory_id"]: result
            for result in lexical_results
        }

        maximum_lexical_score = max(
            (
                result["relevance_score"]
                for result in lexical_results
            ),
            default=0.0,
        )

        results: list[MemoryRetrievalResult] = []

        for memory in candidates_by_id.values():
            lexical_result = lexical_by_id.get(
                memory["memory_id"]
            )

            embedding = embeddings.get(
                (
                    memory["memory_id"],
                    memory["current_version"],
                )
            )

            vector_similarity: float | None = None

            if embedding is not None:
                vector_similarity = _cosine_similarity(
                    query_vector,
                    embedding["vector"],
                )

            has_vector_match = (
                vector_similarity is not None
                and vector_similarity
                >= self._minimum_vector_similarity
            )
            has_lexical_match = (
                lexical_result is not None
            )

            if (
                not has_vector_match
                and not has_lexical_match
            ):
                continue

            lexical_score = (
                lexical_result["relevance_score"]
                if lexical_result is not None
                else 0.0
            )

            normalized_lexical_score = (
                lexical_score
                / maximum_lexical_score
                if maximum_lexical_score > 0.0
                else 0.0
            )

            usable_vector_similarity = (
                max(0.0, vector_similarity)
                if vector_similarity is not None
                else 0.0
            )

            combined_score = (
                self._vector_weight
                * usable_vector_similarity
                + self._lexical_weight
                * normalized_lexical_score
            )

            if (
                has_vector_match
                and has_lexical_match
            ):
                retrieval_method = "hybrid"
            elif has_vector_match:
                retrieval_method = "vector"
            else:
                retrieval_method = "lexical"

            results.append(
                {
                    "memory": memory,
                    "relevance_score": round(
                        combined_score,
                        6,
                    ),
                    "matched_terms": (
                        lexical_result[
                            "matched_terms"
                        ]
                        if lexical_result is not None
                        else []
                    ),
                    "retrieval_method": (
                        retrieval_method
                    ),
                    "vector_similarity": (
                        round(
                            vector_similarity,
                            6,
                        )
                        if vector_similarity
                        is not None
                        else None
                    ),
                }
            )

        results.sort(
            key=lambda result: (
                result["memory"]["memory_id"]
            )
        )
        results.sort(
            key=lambda result: (
                result["memory"]["updated_at"]
            ),
            reverse=True,
        )
        results.sort(
            key=lambda result: (
                result["relevance_score"]
            ),
            reverse=True,
        )

        return results[: request.limit]


deterministic_memory_retrieval_provider = (
    DeterministicMemoryRetrievalProvider()
)

hybrid_memory_retrieval_provider = (
    HybridMemoryRetrievalProvider(
        deterministic_memory_retrieval_provider,
        ollama_embedding_client,
    )
)

memory_retrieval_service = MemoryRetrievalService(
    hybrid_memory_retrieval_provider
)