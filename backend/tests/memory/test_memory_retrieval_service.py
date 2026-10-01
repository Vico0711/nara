import asyncio
from collections.abc import Iterator

import pytest

from app import database
from app.memory.models import MemoryRetrievalResult
from app.memory.retrieval_service import (
    DeterministicMemoryRetrievalProvider,
    MemoryRetrievalRequest,
    MemoryRetrievalService,
    memory_retrieval_service,
)
from app.memory.store import create_memory_record


@pytest.fixture
def isolated_memory_database(
    tmp_path,
    monkeypatch,
) -> Iterator[None]:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-retrieval-service-test.db",
    )

    database.initialize_database()

    yield


def test_default_service_uses_hybrid_provider(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Arquitectura de memoria",
        content="Contenido técnico de NARA.",
        source_type="development_session",
    )

    results = asyncio.run(
        memory_retrieval_service.retrieve(
            "arquitectura memoria"
        )
    )

    assert (
        memory_retrieval_service.provider_name
        == "hybrid_vector_lexical"
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )

    assert (
        results[0]["retrieval_method"]
        == "lexical"
    )
    assert results[0]["vector_similarity"] is None


def test_service_passes_request_to_provider() -> None:
    class RecordingProvider:
        name = "recording"

        def __init__(self) -> None:
            self.request: (
                MemoryRetrievalRequest | None
            ) = None

        async def retrieve(
            self,
            request: MemoryRetrievalRequest,
        ) -> list[MemoryRetrievalResult]:
            self.request = request
            return []

    provider = RecordingProvider()
    service = MemoryRetrievalService(provider)

    results = asyncio.run(
        service.retrieve(
            "decisiones del proyecto",
            project_context_id="project-123",
            memory_types=("semantic",),
            minimum_confidence=0.75,
            limit=3,
        )
    )

    assert results == []
    assert service.provider_name == "recording"
    assert provider.request is not None
    assert provider.request.query == (
        "decisiones del proyecto"
    )
    assert provider.request.project_context_id == (
        "project-123"
    )
    assert provider.request.memory_types == (
        "semantic",
    )
    assert (
        provider.request.minimum_confidence
        == 0.75
    )
    assert provider.request.limit == 3


def test_service_propagates_provider_failure() -> None:
    class FailingProvider:
        name = "failing"

        async def retrieve(
            self,
            request: MemoryRetrievalRequest,
        ) -> list[MemoryRetrievalResult]:
            raise RuntimeError(
                "El proveedor no está disponible."
            )

    service = MemoryRetrievalService(
        FailingProvider()
    )

    with pytest.raises(
        RuntimeError,
        match="no está disponible",
    ):
        asyncio.run(
            service.retrieve("memoria")
        )


def test_deterministic_provider_validates_request(
    isolated_memory_database,
) -> None:
    service = MemoryRetrievalService(
        DeterministicMemoryRetrievalProvider()
    )

    with pytest.raises(ValueError):
        asyncio.run(
            service.retrieve(
                "memoria",
                memory_types="semantic",
            )
        )