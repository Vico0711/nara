import asyncio

from collections.abc import Iterator

import pytest

from app import database
from app.memory.embedding_store import (
    get_memory_embedding,
)
from app.memory.indexing import (
    MemoryIndexingService,
)
from app.memory.ollama_embeddings import (
    OllamaEmbeddingError,
)
from app.memory.store import (
    get_memory_record,
)
from app.tools import memory_remember


class FakeEmbeddingClient:
    model = "embedding-test"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)
        return (0.1, 0.2, 0.3)


class FailingEmbeddingClient:
    model = "embedding-test"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)

        raise OllamaEmbeddingError(
            "Modelo de embeddings no disponible."
        )


@pytest.fixture
def memory_database(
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
        tmp_path / "nara-memory-tool-test.db",
    )

    database.initialize_database()

    yield


def install_indexing_service(
    monkeypatch,
    client,
) -> MemoryIndexingService:
    service = MemoryIndexingService(
        client,
        provider="ollama",
    )

    monkeypatch.setattr(
        memory_remember,
        "memory_indexing_service",
        service,
    )

    return service


def build_arguments() -> dict:
    return {
        "memory_type": "semantic",
        "summary": "  Preferencia visual  ",
        "content": (
            "  Adrián prefiere interfaces "
            "oscuras.  "
        ),
        "sensitivity": "standard",
        "topic": "  Interfaz  ",
    }


def test_remembers_and_indexes_personal_memory(
    memory_database,
    monkeypatch,
) -> None:
    client = FakeEmbeddingClient()

    install_indexing_service(
        monkeypatch,
        client,
    )

    result = asyncio.run(
        memory_remember
        .execute_memory_remember(
            build_arguments()
        )
    )

    assert result["memory_id"]
    assert result["memory_type"] == "semantic"
    assert result["scope_type"] == "personal"
    assert result["project_id"] is None
    assert result["topic"] == "Interfaz"
    assert result["summary"] == (
        "Preferencia visual"
    )
    assert result["content"] == (
        "Adrián prefiere interfaces oscuras."
    )
    assert result["confidence"] == 1.0
    assert result["sensitivity"] == "standard"
    assert (
        result["confirmation_status"]
        == "confirmed"
    )
    assert result["is_active"] is True
    assert result["current_version"] == 1
    assert result["indexing_status"] == "indexed"
    assert result["indexing_detail"] is None
    assert result["embedding_available"] is True
    assert result["embedding_dimensions"] == 3
    assert len(client.calls) == 1

    persisted = get_memory_record(
        result["memory_id"],
        active_only=False,
        include_expired=True,
    )

    assert persisted is not None
    assert persisted["summary"] == (
        "Preferencia visual"
    )

    embedding = get_memory_embedding(
        memory_id=result["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
    )

    assert embedding is not None
    assert embedding["dimensions"] == 3


def test_preserves_memory_when_embedding_is_unavailable(
    memory_database,
    monkeypatch,
) -> None:
    client = FailingEmbeddingClient()

    install_indexing_service(
        monkeypatch,
        client,
    )

    result = asyncio.run(
        memory_remember
        .execute_memory_remember(
            build_arguments()
        )
    )

    assert (
        result["indexing_status"]
        == "unavailable"
    )
    assert result["embedding_available"] is False
    assert result["embedding_dimensions"] is None
    assert result["indexing_detail"] == (
        "Modelo de embeddings no disponible."
    )

    persisted = get_memory_record(
        result["memory_id"],
        active_only=False,
        include_expired=True,
    )

    assert persisted is not None
    assert persisted["is_active"] is True
    assert len(client.calls) == 1


@pytest.mark.parametrize(
    "arguments",
    (
        {},
        {
            "memory_type": "semantic",
            "summary": "Resumen",
            "content": "Contenido",
            "sensitivity": "standard",
            "unexpected": True,
        },
        {
            "memory_type": "procedural",
            "summary": "Resumen",
            "content": "Contenido",
            "sensitivity": "standard",
        },
        {
            "memory_type": 123,
            "summary": "Resumen",
            "content": "Contenido",
            "sensitivity": "standard",
        },
        {
            "memory_type": "semantic",
            "summary": " ",
            "content": "Contenido",
            "sensitivity": "standard",
        },
        {
            "memory_type": "semantic",
            "summary": "Resumen",
            "content": " ",
            "sensitivity": "standard",
        },
        {
            "memory_type": "semantic",
            "summary": "Resumen",
            "content": "Contenido",
            "sensitivity": "private",
        },
        {
            "memory_type": "episodic",
            "summary": "Resumen",
            "content": "Contenido",
            "sensitivity": "standard",
            "topic": 123,
        },
        {
            "memory_type": "semantic",
            "summary": "S" * 501,
            "content": "Contenido",
            "sensitivity": "standard",
        },
        {
            "memory_type": "semantic",
            "summary": "Resumen",
            "content": "C" * 8001,
            "sensitivity": "standard",
        },
    ),
)
def test_rejects_invalid_memory_arguments(
    memory_database,
    monkeypatch,
    arguments,
) -> None:
    client = FakeEmbeddingClient()

    install_indexing_service(
        monkeypatch,
        client,
    )

    with pytest.raises(ValueError):
        asyncio.run(
            memory_remember
            .execute_memory_remember(
                arguments
            )
        )

    assert client.calls == []


def test_verifier_accepts_indexed_memory(
    memory_database,
    monkeypatch,
) -> None:
    install_indexing_service(
        monkeypatch,
        FakeEmbeddingClient(),
    )

    arguments = build_arguments()

    output = asyncio.run(
        memory_remember
        .execute_memory_remember(arguments)
    )

    verification = asyncio.run(
        memory_remember
        .verify_memory_remember(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "database_record_found"
        ]
        is True
    )
    assert (
        verification.evidence[
            "embedding_record_found"
        ]
        is True
    )


def test_verifier_accepts_memory_without_embedding(
    memory_database,
    monkeypatch,
) -> None:
    install_indexing_service(
        monkeypatch,
        FailingEmbeddingClient(),
    )

    arguments = build_arguments()

    output = asyncio.run(
        memory_remember
        .execute_memory_remember(arguments)
    )

    verification = asyncio.run(
        memory_remember
        .verify_memory_remember(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "database_record_found"
        ]
        is True
    )
    assert (
        verification.evidence[
            "embedding_record_found"
        ]
        is False
    )


def test_verifier_rejects_tampered_memory(
    memory_database,
    monkeypatch,
) -> None:
    install_indexing_service(
        monkeypatch,
        FakeEmbeddingClient(),
    )

    arguments = build_arguments()

    output = asyncio.run(
        memory_remember
        .execute_memory_remember(arguments)
    )

    output["content"] = (
        "Contenido alterado después de ejecutar."
    )
    output["embedding_dimensions"] = 99

    verification = asyncio.run(
        memory_remember
        .verify_memory_remember(
            arguments,
            output,
        )
    )

    assert verification.passed is False

    assert any(
        "content no coincide"
        in issue
        for issue in verification.evidence[
            "issues"
        ]
    )
    assert (
        "El resultado no coincide con el "
        "recuerdo persistido."
        in verification.evidence["issues"]
    )
    assert (
        "La dimensión informada no coincide "
        "con el embedding persistido."
        in verification.evidence["issues"]
    )