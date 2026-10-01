import asyncio

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest

from app import database
from app.memory.embedding_store import (
    get_memory_embedding,
)
from app.memory.indexing import (
    MemoryIndexingService,
)
from app.memory.lifecycle import (
    deactivate_memory_record,
)
from app.memory.ollama_embeddings import (
    OllamaEmbeddingError,
)
from app.memory.store import (
    create_memory_record,
)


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


class SelectiveFailingEmbeddingClient:
    model = "embedding-test"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)

        if "Resumen: Memoria defectuosa" in text:
            raise RuntimeError(
                "Fallo individual de indexación."
            )

        return (0.4, 0.5, 0.6)


class UnavailableEmbeddingClient:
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
        tmp_path / "nara-memory-reindexing-test.db",
    )

    database.initialize_database()

    yield


def build_service(
    client: (
        FakeEmbeddingClient
        | SelectiveFailingEmbeddingClient
        | UnavailableEmbeddingClient
    ),
) -> MemoryIndexingService:
    return MemoryIndexingService(
        client,
        provider="ollama",
    )


def create_test_memory(
    *,
    memory_type: str = "semantic",
    summary: str = "Memoria de prueba",
    expires_at: datetime | None = None,
):
    return create_memory_record(
        memory_type=memory_type,
        scope_type="personal",
        summary=summary,
        content="Contenido persistente de prueba.",
        source_type="test",
        expires_at=expires_at,
    )


def test_reindexes_only_eligible_memories_in_batches(
    isolated_memory_database,
) -> None:
    semantic = create_test_memory(
        memory_type="semantic",
        summary="Memoria semántica",
    )
    episodic = create_test_memory(
        memory_type="episodic",
        summary="Memoria episódica",
    )
    procedural = create_test_memory(
        memory_type="procedural",
        summary="Memoria procedimental",
    )
    inactive = create_test_memory(
        memory_type="semantic",
        summary="Memoria inactiva",
    )
    expired = create_test_memory(
        memory_type="episodic",
        summary="Memoria expirada",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=1)
        ),
    )

    deactivate_memory_record(
        inactive["memory_id"],
        reason="Desactivación de prueba.",
    )

    expired_at = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE memories
            SET expires_at = ?
            WHERE memory_id = ?
            """,
            (
                expired_at,
                expired["memory_id"],
            ),
        )

    client = FakeEmbeddingClient()
    service = build_service(client)

    report = asyncio.run(
        service.reindex_existing_memories(
            batch_size=1
        )
    )

    assert report.reviewed == 2
    assert report.indexed == 2
    assert report.already_current == 0
    assert report.skipped == 0
    assert report.failed == 0
    assert report.failures == ()
    assert len(client.calls) == 2

    for memory in (semantic, episodic):
        embedding = get_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=(
                memory["current_version"]
            ),
            provider="ollama",
            model="embedding-test",
        )

        assert embedding is not None

    for memory in (
        procedural,
        inactive,
        expired,
    ):
        embedding = get_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=(
                memory["current_version"]
            ),
            provider="ollama",
            model="embedding-test",
        )

        assert embedding is None


def test_reindexing_is_idempotent(
    isolated_memory_database,
) -> None:
    create_test_memory(
        summary="Memoria idempotente"
    )

    client = FakeEmbeddingClient()
    service = build_service(client)

    first_report = asyncio.run(
        service.reindex_existing_memories()
    )
    second_report = asyncio.run(
        service.reindex_existing_memories()
    )

    assert first_report.reviewed == 1
    assert first_report.indexed == 1
    assert first_report.already_current == 0

    assert second_report.reviewed == 1
    assert second_report.indexed == 0
    assert second_report.already_current == 1
    assert second_report.skipped == 0
    assert second_report.failed == 0

    assert len(client.calls) == 1


def test_continues_after_individual_failure(
    isolated_memory_database,
) -> None:
    defective = create_test_memory(
        summary="Memoria defectuosa"
    )
    valid = create_test_memory(
        summary="Memoria válida"
    )

    client = SelectiveFailingEmbeddingClient()
    service = build_service(client)

    report = asyncio.run(
        service.reindex_existing_memories(
            batch_size=1
        )
    )

    assert report.reviewed == 2
    assert report.indexed == 1
    assert report.already_current == 0
    assert report.skipped == 0
    assert report.failed == 1
    assert len(report.failures) == 1

    failure = report.failures[0]

    assert failure.memory_id == defective["memory_id"]
    assert failure.error_type == "RuntimeError"
    assert failure.detail == (
        "Fallo individual de indexación."
    )
    assert len(client.calls) == 2

    defective_embedding = get_memory_embedding(
        memory_id=defective["memory_id"],
        version_number=(
            defective["current_version"]
        ),
        provider="ollama",
        model="embedding-test",
    )
    valid_embedding = get_memory_embedding(
        memory_id=valid["memory_id"],
        version_number=valid["current_version"],
        provider="ollama",
        model="embedding-test",
    )

    assert defective_embedding is None
    assert valid_embedding is not None


def test_reports_unavailable_embeddings_and_continues(
    isolated_memory_database,
) -> None:
    create_test_memory(
        memory_type="semantic",
        summary="Memoria semántica",
    )
    create_test_memory(
        memory_type="episodic",
        summary="Memoria episódica",
    )

    client = UnavailableEmbeddingClient()
    service = build_service(client)

    report = asyncio.run(
        service.reindex_existing_memories(
            batch_size=1
        )
    )

    assert report.reviewed == 2
    assert report.indexed == 0
    assert report.already_current == 0
    assert report.skipped == 0
    assert report.failed == 2
    assert len(report.failures) == 2
    assert len(client.calls) == 2

    assert {
        failure.error_type
        for failure in report.failures
    } == {
        "OllamaEmbeddingError"
    }

    assert {
        failure.detail
        for failure in report.failures
    } == {
        "Modelo de embeddings no disponible."
    }


@pytest.mark.parametrize(
    "batch_size",
    (
        True,
        0,
        101,
    ),
)
def test_rejects_invalid_reindexing_batch_size(
    batch_size,
) -> None:
    service = build_service(
        FakeEmbeddingClient()
    )

    with pytest.raises(
        ValueError,
        match=(
            "batch_size debe ser un entero "
            "entre 1 y 100"
        ),
    ):
        asyncio.run(
            service.reindex_existing_memories(
                batch_size=batch_size
            )
        )