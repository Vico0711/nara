import json
import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest

from app import database
from app.memory.embedding_store import (
    compute_embedding_content_hash,
    get_memory_embedding,
    get_memory_embeddings_for_versions,
    save_memory_embedding,
)
from app.memory.revisions import correct_memory_record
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
        tmp_path / "nara-embedding-store-test.db",
    )

    database.initialize_database()

    yield


def test_saves_and_gets_memory_embedding(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de interfaz",
        content="Adrián prefiere una interfaz oscura.",
        source_type="conversation",
    )

    source_text = (
        "Preferencia de interfaz\n"
        "Adrián prefiere una interfaz oscura."
    )

    saved = save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text=source_text,
        vector=(0.1, 0.2, 0.3),
    )

    recovered = get_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
    )

    assert recovered == saved
    assert saved["dimensions"] == 3
    assert saved["vector"] == (
        0.1,
        0.2,
        0.3,
    )
    assert saved["content_hash"] == (
        compute_embedding_content_hash(
            source_text
        )
    )

    with database.database_connection() as connection:
        raw_row = connection.execute(
            """
            SELECT vector_json
            FROM memory_embeddings
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()

    assert json.loads(
        raw_row["vector_json"]
    ) == [
        0.1,
        0.2,
        0.3,
    ]


def test_upserts_same_embedding_identity(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria",
        content="Contenido original.",
        source_type="test",
    )

    save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Texto original",
        vector=(0.1, 0.2),
    )

    updated = save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Texto actualizado",
        vector=(0.3, 0.4, 0.5),
    )

    assert updated["dimensions"] == 3
    assert updated["vector"] == (
        0.3,
        0.4,
        0.5,
    )
    assert updated["content_hash"] == (
        compute_embedding_content_hash(
            "Texto actualizado"
        )
    )

    with database.database_connection() as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM memory_embeddings
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()[0]

    assert count == 1


def test_preserves_embeddings_per_version(
    isolated_memory_database,
) -> None:
    original = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Resumen original",
        content="Contenido original.",
        source_type="test",
    )

    corrected = correct_memory_record(
        original["memory_id"],
        content="Contenido corregido.",
        reason="Corrección de prueba.",
    )

    first = save_memory_embedding(
        memory_id=original["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Versión uno",
        vector=(0.1, 0.2),
    )

    second = save_memory_embedding(
        memory_id=corrected["memory_id"],
        version_number=2,
        provider="ollama",
        model="embedding-test",
        source_text="Versión dos",
        vector=(0.3, 0.4),
    )

    recovered = (
        get_memory_embeddings_for_versions(
            (
                (
                    original["memory_id"],
                    1,
                ),
                (
                    corrected["memory_id"],
                    2,
                ),
            ),
            provider="ollama",
            model="embedding-test",
        )
    )

    assert recovered == {
        (
            original["memory_id"],
            1,
        ): first,
        (
            corrected["memory_id"],
            2,
        ): second,
    }


def test_batch_lookup_filters_provider_and_model(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria",
        content="Contenido.",
        source_type="test",
    )

    expected = save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="expected-model",
        source_text="Texto",
        vector=(0.1, 0.2),
    )

    save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="other-model",
        source_text="Texto",
        vector=(0.3, 0.4),
    )

    recovered = (
        get_memory_embeddings_for_versions(
            (
                (
                    memory["memory_id"],
                    1,
                ),
                (
                    memory["memory_id"],
                    1,
                ),
            ),
            provider="ollama",
            model="expected-model",
        )
    )

    assert recovered == {
        (
            memory["memory_id"],
            1,
        ): expected,
    }


@pytest.mark.parametrize(
    "vector",
    (
        (),
        (True, 0.1),
        ("invalid", 0.1),
        (float("nan"), 0.1),
        (float("inf"), 0.1),
        (0.0, 0.0),
    ),
)
def test_rejects_invalid_embedding_vector(
    isolated_memory_database,
    vector: Any,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria",
        content="Contenido.",
        source_type="test",
    )

    with pytest.raises(ValueError):
        save_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=1,
            provider="ollama",
            model="embedding-test",
            source_text="Texto",
            vector=vector,
        )


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "memory_id": "",
            "version_number": 1,
            "provider": "ollama",
            "model": "embedding-test",
            "source_text": "Texto",
        },
        {
            "memory_id": "memory-id",
            "version_number": 0,
            "provider": "ollama",
            "model": "embedding-test",
            "source_text": "Texto",
        },
        {
            "memory_id": "memory-id",
            "version_number": 1,
            "provider": "",
            "model": "embedding-test",
            "source_text": "Texto",
        },
        {
            "memory_id": "memory-id",
            "version_number": 1,
            "provider": "ollama",
            "model": "",
            "source_text": "Texto",
        },
        {
            "memory_id": "memory-id",
            "version_number": 1,
            "provider": "ollama",
            "model": "embedding-test",
            "source_text": " ",
        },
    ),
)
def test_rejects_invalid_embedding_metadata(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        save_memory_embedding(
            **arguments,
            vector=(0.1, 0.2),
        )


def test_rejects_unknown_memory_version(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria",
        content="Contenido.",
        source_type="test",
    )

    with pytest.raises(sqlite3.IntegrityError):
        save_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=99,
            provider="ollama",
            model="embedding-test",
            source_text="Texto",
            vector=(0.1, 0.2),
        )


def test_detects_corrupt_stored_embedding(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria",
        content="Contenido.",
        source_type="test",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            INSERT INTO memory_embeddings (
                memory_id,
                version_number,
                provider,
                model,
                dimensions,
                vector_json,
                content_hash,
                created_at
            )
            VALUES (?, 1, ?, ?, 2, ?, ?, ?)
            """,
            (
                memory["memory_id"],
                "ollama",
                "embedding-test",
                "not-json",
                "a" * 64,
                "2026-09-30T00:00:00+00:00",
            ),
        )

    with pytest.raises(RuntimeError):
        get_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=1,
            provider="ollama",
            model="embedding-test",
        )


def test_batch_lookup_limits_references(
    isolated_memory_database,
) -> None:
    references = tuple(
        (
            f"memory-{index}",
            1,
        )
        for index in range(101)
    )

    with pytest.raises(ValueError):
        get_memory_embeddings_for_versions(
            references,
            provider="ollama",
            model="embedding-test",
        )