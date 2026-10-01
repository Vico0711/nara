import sqlite3
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest

from app import database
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
        tmp_path / "nara-embedding-schema-test.db",
    )

    database.initialize_database()

    yield


def test_initializes_memory_embedding_schema(
    isolated_memory_database,
) -> None:
    with database.database_connection() as connection:
        table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'memory_embeddings'
            """
        ).fetchone()

        columns = connection.execute(
            """
            PRAGMA table_info(memory_embeddings)
            """
        ).fetchall()

        index = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
            AND name = (
                'idx_memory_embeddings_provider_model'
            )
            """
        ).fetchone()

        foreign_keys = connection.execute(
            """
            PRAGMA foreign_key_list(
                memory_embeddings
            )
            """
        ).fetchall()

    assert table is not None

    assert {
        str(row["name"])
        for row in columns
    } == {
        "memory_id",
        "version_number",
        "provider",
        "model",
        "dimensions",
        "vector_json",
        "content_hash",
        "created_at",
    }

    assert index is not None

    foreign_key_columns = {
        (
            str(row["from"]),
            str(row["to"]),
            str(row["table"]),
            str(row["on_delete"]).upper(),
        )
        for row in foreign_keys
    }

    assert foreign_key_columns == {
        (
            "memory_id",
            "memory_id",
            "memory_versions",
            "CASCADE",
        ),
        (
            "version_number",
            "version_number",
            "memory_versions",
            "CASCADE",
        ),
    }


def test_upgrades_version_five_database(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria anterior",
        content=(
            "Esta memoria debe sobrevivir "
            "a la migración vectorial."
        ),
        source_type="test",
    )

    with database.database_connection() as connection:
        connection.execute(
            "DROP TABLE memory_embeddings"
        )

        connection.execute(
            """
            UPDATE schema_metadata
            SET value = '5'
            WHERE key = 'schema_version'
            """
        )

    database.initialize_database()

    schema_version, _ = (
        database.get_database_status()
    )

    with database.database_connection() as connection:
        embedding_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'memory_embeddings'
            """
        ).fetchone()

        preserved_memory = connection.execute(
            """
            SELECT memory_id
            FROM memories
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()

        preserved_version = connection.execute(
            """
            SELECT version_number
            FROM memory_versions
            WHERE memory_id = ?
              AND version_number = 1
            """,
            (memory["memory_id"],),
        ).fetchone()

    assert schema_version == 6
    assert embedding_table is not None
    assert preserved_memory is not None
    assert preserved_version is not None


@pytest.mark.parametrize(
    (
        "provider",
        "model",
        "dimensions",
        "vector_json",
        "content_hash",
        "version_number",
    ),
    (
        (
            "",
            "embedding-test",
            2,
            "[0.1,0.2]",
            "a" * 64,
            1,
        ),
        (
            "ollama",
            "",
            2,
            "[0.1,0.2]",
            "a" * 64,
            1,
        ),
        (
            "ollama",
            "embedding-test",
            0,
            "[0.1,0.2]",
            "a" * 64,
            1,
        ),
        (
            "ollama",
            "embedding-test",
            2,
            "",
            "a" * 64,
            1,
        ),
        (
            "ollama",
            "embedding-test",
            2,
            "[0.1,0.2]",
            "short",
            1,
        ),
        (
            "ollama",
            "embedding-test",
            2,
            "[0.1,0.2]",
            "a" * 64,
            999,
        ),
    ),
)
def test_rejects_invalid_embedding_record(
    isolated_memory_database,
    provider: str,
    model: str,
    dimensions: int,
    vector_json: str,
    content_hash: str,
    version_number: int,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria vectorial",
        content="Contenido de prueba.",
        source_type="test",
    )

    with pytest.raises(sqlite3.IntegrityError):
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
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    memory["memory_id"],
                    version_number,
                    provider,
                    model,
                    dimensions,
                    vector_json,
                    content_hash,
                    str(uuid4()),
                ),
            )