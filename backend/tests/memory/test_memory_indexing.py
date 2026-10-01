import asyncio
import pytest
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from app import database
from app.memory.context import (
    get_contextual_memory_record,
)
from app.memory.embedding_store import (
    get_memory_embedding,
)
from app.memory.indexing import (
    MemoryIndexingService,
    build_memory_embedding_text,
)
from app.memory.lifecycle import (
    deactivate_memory_record,
)
from app.memory.ollama_embeddings import (
    OllamaEmbeddingError,
)
from app.memory.store import (
    create_memory_record,
    get_memory_record,
)


class FakeEmbeddingClient:
    model = "embedding-test"

    def __init__(
        self,
        vectors: list[tuple[float, ...]],
    ) -> None:
        self._vectors = list(vectors)
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)
        return self._vectors.pop(0)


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
        tmp_path / "nara-memory-indexing-test.db",
    )

    database.initialize_database()

    yield

def build_service(
    client: FakeEmbeddingClient
    | FailingEmbeddingClient,
) -> MemoryIndexingService:
    return MemoryIndexingService(
        client,
        provider="ollama",
    )


def create_test_project() -> dict[str, object]:
    return database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )


def test_builds_stable_embedding_text() -> None:
    memory = {
        "memory_id": "memory-1",
        "memory_type": "semantic",
        "scope_type": "personal",
        "project_id": None,
        "topic": "Interfaz",
        "source_type": "conversation",
        "source_reference": None,
        "confidence": 1.0,
        "sensitivity": "standard",
        "confirmation_status": "not_required",
        "expires_at": None,
        "is_active": True,
        "deactivated_at": None,
        "current_version": 1,
        "created_at": "2026-09-30T00:00:00+00:00",
        "updated_at": "2026-09-30T00:00:00+00:00",
        "version_number": 1,
        "summary": "Preferencia visual",
        "content": "Adrián prefiere el modo oscuro.",
        "change_kind": "created",
        "change_reason": None,
        "created_by": "user",
        "version_created_at": (
            "2026-09-30T00:00:00+00:00"
        ),
    }

    assert build_memory_embedding_text(
        memory
    ) == (
        "Tipo: semantic\n"
        "Tema: Interfaz\n"
        "Resumen: Preferencia visual\n"
        "Contenido: Adrián prefiere el modo oscuro."
    )


def test_indexes_new_memory(
    isolated_memory_database,
) -> None:
    client = FakeEmbeddingClient(
        [(0.1, 0.2, 0.3)]
    )
    service = build_service(client)

    outcome = asyncio.run(
        service.create_and_index_memory(
            memory_type="semantic",
            scope_type="personal",
            summary="Preferencia visual",
            content="Adrián prefiere el modo oscuro.",
            source_type="conversation",
            topic="Interfaz",
        )
    )

    assert outcome.status == "indexed"
    assert outcome.embedding is not None
    assert outcome.embedding["vector"] == (
        0.1,
        0.2,
        0.3,
    )
    assert len(client.calls) == 1

    stored = get_memory_embedding(
        memory_id=outcome.memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
    )

    assert stored == outcome.embedding


def test_skips_embedding_when_already_current(
    isolated_memory_database,
) -> None:
    client = FakeEmbeddingClient(
        [(0.1, 0.2)]
    )
    service = build_service(client)

    first = asyncio.run(
        service.create_and_index_memory(
            memory_type="semantic",
            scope_type="personal",
            summary="Preferencia",
            content="Contenido persistente.",
            source_type="conversation",
        )
    )

    second = asyncio.run(
        service.index_memory(first.memory)
    )

    assert first.status == "indexed"
    assert second.status == "already_current"
    assert second.embedding == first.embedding
    assert len(client.calls) == 1


def test_indexes_each_corrected_version(
    isolated_memory_database,
) -> None:
    project = create_test_project()

    client = FakeEmbeddingClient(
        [
            (0.1, 0.2),
            (0.3, 0.4),
        ]
    )
    service = build_service(client)

    created = asyncio.run(
        service.create_and_index_memory(
            memory_type="semantic",
            scope_type="project",
            project_context_id=str(
                project["project_id"]
            ),
            summary="Decisión inicial",
            content="Contenido inicial.",
            source_type="development_session",
        )
    )

    corrected = asyncio.run(
        service.correct_and_index_memory(
            created.memory["memory_id"],
            project_context_id=str(
                project["project_id"]
            ),
            content="Contenido corregido.",
            reason="Corrección técnica.",
        )
    )

    assert created.status == "indexed"
    assert corrected.status == "indexed"
    assert corrected.memory["current_version"] == 2
    assert len(client.calls) == 2

    first_embedding = get_memory_embedding(
        memory_id=created.memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
    )

    second_embedding = get_memory_embedding(
        memory_id=created.memory["memory_id"],
        version_number=2,
        provider="ollama",
        model="embedding-test",
    )

    assert first_embedding is not None
    assert second_embedding is not None
    assert first_embedding["vector"] == (
        0.1,
        0.2,
    )
    assert second_embedding["vector"] == (
        0.3,
        0.4,
    )


def test_preserves_memory_when_embedding_is_unavailable(
    isolated_memory_database,
) -> None:
    client = FailingEmbeddingClient()
    service = build_service(client)

    outcome = asyncio.run(
        service.create_and_index_memory(
            memory_type="semantic",
            scope_type="personal",
            summary="Memoria sin vector",
            content=(
                "El recuerdo debe persistir aunque "
                "Ollama falle."
            ),
            source_type="conversation",
        )
    )

    assert outcome.status == "unavailable"
    assert outcome.embedding is None
    assert outcome.detail == (
        "Modelo de embeddings no disponible."
    )

    recovered = get_contextual_memory_record(
        outcome.memory["memory_id"]
    )

    assert recovered == outcome.memory
    assert len(client.calls) == 1


def test_skips_unsupported_inactive_and_expired_memories(
    isolated_memory_database,
) -> None:
    client = FakeEmbeddingClient([])
    service = build_service(client)

    procedural = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento",
        content="Contenido procedimental.",
        source_type="system",
        created_by="system",
    )

    inactive = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria inactiva",
        content="Contenido inactivo.",
        source_type="test",
    )

    expiring = create_memory_record(
        memory_type="episodic",
        scope_type="personal",
        summary="Memoria temporal",
        content="Contenido temporal.",
        source_type="test",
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
                expiring["memory_id"],
            ),
        )

    inactive_record = get_memory_record(
        inactive["memory_id"],
        active_only=False,
        include_expired=True,
    )

    expired_record = get_memory_record(
        expiring["memory_id"],
        active_only=False,
        include_expired=True,
    )

    assert inactive_record is not None
    assert expired_record is not None

    procedural_outcome = asyncio.run(
        service.index_memory(procedural)
    )

    inactive_outcome = asyncio.run(
        service.index_memory(inactive_record)
    )

    expired_outcome = asyncio.run(
        service.index_memory(expired_record)
    )

    assert procedural_outcome.status == "skipped"
    assert procedural_outcome.detail == (
        "unsupported_memory_type"
    )

    assert inactive_outcome.status == "skipped"
    assert inactive_outcome.detail == (
        "inactive_memory"
    )

    assert expired_outcome.status == "skipped"
    assert expired_outcome.detail == (
        "expired_memory"
    )

    assert client.calls == []