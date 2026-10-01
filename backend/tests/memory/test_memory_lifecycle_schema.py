import sqlite3
from collections.abc import Iterator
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
        tmp_path / "nara-memory-lifecycle-test.db",
    )

    database.initialize_database()

    yield


def test_initializes_memory_lifecycle_schema(
    isolated_memory_database,
) -> None:
    with database.database_connection() as connection:
        table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'memory_lifecycle_events'
            """
        ).fetchone()

        columns = connection.execute(
            """
            PRAGMA table_info(
                memory_lifecycle_events
            )
            """
        ).fetchall()

        index = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
            AND name = (
                'idx_memory_lifecycle_memory_created'
            )
            """
        ).fetchone()

        foreign_keys = connection.execute(
            """
            PRAGMA foreign_key_list(
                memory_lifecycle_events
            )
            """
        ).fetchall()

    assert table is not None

    assert {
        str(row["name"])
        for row in columns
    } == {
        "event_id",
        "memory_id",
        "event_type",
        "reason",
        "created_by",
        "created_at",
    }

    assert index is not None

    assert any(
        str(row["table"]) == "memories"
        and str(row["from"]) == "memory_id"
        and str(row["to"]) == "memory_id"
        and str(row["on_delete"]).upper()
        == "CASCADE"
        for row in foreign_keys
    )


def test_upgrades_version_four_database(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria anterior",
        content=(
            "Esta memoria debe sobrevivir "
            "a la migración."
        ),
        source_type="test",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            DROP TABLE memory_lifecycle_events
            """
        )

        connection.execute(
            """
            UPDATE schema_metadata
            SET value = '4'
            WHERE key = 'schema_version'
            """
        )

    database.initialize_database()

    schema_version, _ = (
        database.get_database_status()
    )

    with database.database_connection() as connection:
        lifecycle_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'memory_lifecycle_events'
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
            """,
            (memory["memory_id"],),
        ).fetchone()

    assert schema_version == 6
    assert lifecycle_table is not None
    assert preserved_memory is not None
    assert preserved_version is not None
    assert preserved_version["version_number"] == 1


@pytest.mark.parametrize(
    (
        "event_type",
        "reason",
        "created_by",
    ),
    (
        (
            "deleted",
            "Razón válida.",
            "user",
        ),
        (
            "deactivated",
            "",
            "user",
        ),
        (
            "restored",
            "Razón válida.",
            "unknown",
        ),
    ),
)
def test_rejects_invalid_lifecycle_event(
    isolated_memory_database,
    event_type: str,
    reason: str,
    created_by: str,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria de prueba",
        content="Contenido de prueba.",
        source_type="test",
    )

    with pytest.raises(sqlite3.IntegrityError):
        with database.database_connection() as connection:
            connection.execute(
                """
                INSERT INTO memory_lifecycle_events (
                    event_id,
                    memory_id,
                    event_type,
                    reason,
                    created_by,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    memory["memory_id"],
                    event_type,
                    reason,
                    created_by,
                    "2026-09-30T00:00:00+00:00",
                ),
            )