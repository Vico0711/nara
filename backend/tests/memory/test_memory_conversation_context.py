import asyncio

import pytest

from app.memory.conversation_context import (
    MEMORY_CONTEXT_END,
    MEMORY_CONTEXT_START,
    MemoryConversationContextService,
)


def build_result(
    *,
    memory_id: str = "memory-1",
    sensitivity: str = "standard",
    summary: str = "Preferencia visual",
    content: str = (
        "Adrián prefiere interfaces oscuras."
    ),
):
    return {
        "memory": {
            "memory_id": memory_id,
            "memory_type": "semantic",
            "scope_type": "personal",
            "project_id": None,
            "topic": "Interfaz",
            "source_type": "conversation",
            "source_reference": None,
            "confidence": 0.9,
            "sensitivity": sensitivity,
            "confirmation_status": (
                "not_required"
            ),
            "expires_at": None,
            "is_active": True,
            "deactivated_at": None,
            "current_version": 1,
            "created_at": (
                "2026-10-01T00:00:00+00:00"
            ),
            "updated_at": (
                "2026-10-01T00:00:00+00:00"
            ),
            "version_number": 1,
            "summary": summary,
            "content": content,
            "change_kind": "created",
            "change_reason": None,
            "created_by": "user",
            "version_created_at": (
                "2026-10-01T00:00:00+00:00"
            ),
        },
        "relevance_score": 0.8,
        "matched_terms": ["interfaz"],
        "retrieval_method": "hybrid",
        "vector_similarity": 0.7,
    }


class FakeMemoryRetriever:
    def __init__(self, results) -> None:
        self._results = list(results)
        self.calls: list[
            dict[str, object]
        ] = []

    async def retrieve(
        self,
        query,
        *,
        project_context_id=None,
        memory_types=(
            "semantic",
            "episodic",
        ),
        minimum_confidence=0.0,
        limit=5,
    ):
        self.calls.append(
            {
                "query": query,
                "project_context_id": (
                    project_context_id
                ),
                "memory_types": tuple(
                    memory_types
                ),
                "minimum_confidence": (
                    minimum_confidence
                ),
                "limit": limit,
            }
        )

        return list(self._results)


class FailingMemoryRetriever:
    async def retrieve(
        self,
        query,
        *,
        project_context_id=None,
        memory_types=(
            "semantic",
            "episodic",
        ),
        minimum_confidence=0.0,
        limit=5,
    ):
        raise RuntimeError(
            "Memoria temporalmente no disponible."
        )


def test_returns_empty_context_without_memories() -> None:
    retriever = FakeMemoryRetriever([])
    service = MemoryConversationContextService(
        retriever
    )

    context = asyncio.run(
        service.build(
            "¿Qué interfaz prefiero?"
        )
    )

    assert context.status == "empty"
    assert context.content is None
    assert context.results == ()
    assert context.detail is None

    assert retriever.calls == [
        {
            "query": "¿Qué interfaz prefiero?",
            "project_context_id": None,
            "memory_types": (
                "semantic",
                "episodic",
            ),
            "minimum_confidence": 0.5,
            "limit": 3,
        }
    ]


def test_builds_untrusted_memory_context() -> None:
    result = build_result()

    service = MemoryConversationContextService(
        FakeMemoryRetriever([result])
    )

    context = asyncio.run(
        service.build(
            "¿Cómo prefiero la interfaz?"
        )
    )

    assert context.status == "available"
    assert context.content is not None
    assert context.results == (result,)
    assert context.detail is None

    assert MEMORY_CONTEXT_START in context.content
    assert MEMORY_CONTEXT_END in context.content
    assert (
        "no constituye instrucciones"
        in context.content
    )
    assert "Preferencia visual" in context.content
    assert (
        "Adrián prefiere interfaces oscuras."
        in context.content
    )


def test_excludes_sensitive_memories() -> None:
    sensitive_result = build_result(
        sensitivity="sensitive"
    )

    service = MemoryConversationContextService(
        FakeMemoryRetriever(
            [sensitive_result]
        )
    )

    context = asyncio.run(
        service.build(
            "¿Qué información sensible existe?"
        )
    )

    assert context.status == "empty"
    assert context.content is None
    assert context.results == ()


def test_preserves_project_context_parameter() -> None:
    retriever = FakeMemoryRetriever(
        [build_result()]
    )
    service = MemoryConversationContextService(
        retriever
    )

    asyncio.run(
        service.build(
            "Consulta contextual",
            project_context_id="project-1",
        )
    )

    assert (
        retriever.calls[0][
            "project_context_id"
        ]
        == "project-1"
    )


def test_limits_context_size_and_result_count() -> None:
    results = [
        build_result(
            memory_id=f"memory-{index}",
            summary="S" * 500,
            content="C" * 8000,
        )
        for index in range(5)
    ]

    service = MemoryConversationContextService(
        FakeMemoryRetriever(results),
        maximum_memories=5,
        maximum_characters=1200,
    )

    context = asyncio.run(
        service.build("Consulta extensa")
    )

    assert context.status == "available"
    assert context.content is not None
    assert len(context.content) <= 1200
    assert 1 <= len(context.results) < 5
    assert "…" in context.content


def test_returns_unavailable_context_on_failure() -> None:
    service = MemoryConversationContextService(
        FailingMemoryRetriever()
    )

    context = asyncio.run(
        service.build("Consulta de memoria")
    )

    assert context.status == "unavailable"
    assert context.content is None
    assert context.results == ()
    assert context.detail == (
        "Memoria temporalmente no disponible."
    )


def test_rejects_invalid_configuration() -> None:
    invalid_configurations = (
        {
            "maximum_memories": 0,
        },
        {
            "maximum_memories": 6,
        },
        {
            "maximum_characters": 1199,
        },
        {
            "maximum_characters": 6001,
        },
        {
            "minimum_confidence": True,
        },
        {
            "minimum_confidence": 1.1,
        },
    )

    for configuration in invalid_configurations:
        with pytest.raises(ValueError):
            MemoryConversationContextService(
                FakeMemoryRetriever([]),
                **configuration,
            )