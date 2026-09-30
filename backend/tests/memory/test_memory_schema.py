import sqlite3

import pytest

from app import database


@pytest.fixture
def memory_database(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-memory-test.db",
    )

    database.initialize_database()


def test_initializes_memory_schema(
    memory_database,
) -> None:
    with database.database_connection() as connection:
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN (
                  'memories',
                  'memory_versions',
                  'memory_relations'
              )
            ORDER BY name
            """
        ).fetchall()

        memory_columns = connection.execute(
            "PRAGMA table_info(memories)"
        ).fetchall()

        version_columns = connection.execute(
            "PRAGMA table_info(memory_versions)"
        ).fetchall()

        relation_columns = connection.execute(
            "PRAGMA table_info(memory_relations)"
        ).fetchall()

        indexes = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
            AND name IN (
                'idx_memories_active_scope_updated',
                'idx_memories_active_type_updated',
                'idx_memory_versions_memory_created',
                'idx_memory_relations_target'
            )
            ORDER BY name
            """
        ).fetchall()

        memory_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(memories)"
        ).fetchall()

        version_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(memory_versions)"
        ).fetchall()

        relation_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(memory_relations)"
        ).fetchall()

    assert {
        str(row["name"])
        for row in tables
    } == {
        "memories",
        "memory_versions",
        "memory_relations",
    }

    assert {
        str(row["name"])
        for row in memory_columns
    } == {
        "memory_id",
        "memory_type",
        "scope_type",
        "project_id",
        "topic",
        "source_type",
        "source_reference",
        "confidence",
        "sensitivity",
        "confirmation_status",
        "expires_at",
        "is_active",
        "deactivated_at",
        "current_version",
        "created_at",
        "updated_at",
    }

    assert {
        str(row["name"])
        for row in version_columns
    } == {
        "memory_id",
        "version_number",
        "summary",
        "content",
        "change_kind",
        "change_reason",
        "created_by",
        "created_at",
    }

    assert {
        str(row["name"])
        for row in relation_columns
    } == {
        "source_memory_id",
        "target_memory_id",
        "relation_type",
        "created_by",
        "created_at",
    }

    assert {
        str(row["name"])
        for row in indexes
    } == {
        "idx_memories_active_scope_updated",
        "idx_memories_active_type_updated",
        "idx_memory_versions_memory_created",
        "idx_memory_relations_target",
    }

    assert {
        (
            str(row["from"]),
            str(row["table"]),
            str(row["to"]),
        )
        for row in memory_foreign_keys
    } == {
        (
            "project_id",
            "projects",
            "project_id",
        ),
    }

    assert {
        (
            str(row["from"]),
            str(row["table"]),
            str(row["to"]),
        )
        for row in version_foreign_keys
    } == {
        (
            "memory_id",
            "memories",
            "memory_id",
        ),
    }

    assert {
        (
            str(row["from"]),
            str(row["table"]),
            str(row["to"]),
        )
        for row in relation_foreign_keys
    } == {
        (
            "source_memory_id",
            "memories",
            "memory_id",
        ),
        (
            "target_memory_id",
            "memories",
            "memory_id",
        ),
    }


def test_upgrades_version_three_database(
    memory_database,
) -> None:
    project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    note = database.create_note_record(
        title="Nota conservada",
        content="Contenido previo a la memoria avanzada.",
    )

    with database.database_connection() as connection:
        connection.execute(
            "DROP TABLE memory_relations"
        )
        connection.execute(
            "DROP TABLE memory_versions"
        )
        connection.execute(
            "DROP TABLE memories"
        )
        connection.execute(
            """
            UPDATE schema_metadata
            SET value = '3'
            WHERE key = 'schema_version'
            """
        )

    database.initialize_database()

    schema_version, _ = (
        database.get_database_status()
    )

    with database.database_connection() as connection:
        memory_tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN (
                  'memories',
                  'memory_versions',
                  'memory_relations'
              )
            """
        ).fetchall()

    assert schema_version == 5
    assert len(memory_tables) == 3
    assert (
        database.get_project_record(
            project["project_id"]
        )
        == project
    )
    assert (
        database.get_note_record(
            note["note_id"]
        )
        == note
    )


def test_memory_schema_is_idempotent(
    memory_database,
) -> None:
    created_at = (
        "2026-09-29T00:00:00+00:00"
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            INSERT INTO memories (
                memory_id,
                memory_type,
                scope_type,
                source_type,
                confidence,
                sensitivity,
                confirmation_status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "memory-test",
                "semantic",
                "personal",
                "user",
                1.0,
                "standard",
                "confirmed",
                created_at,
                created_at,
            ),
        )

        connection.execute(
            """
            INSERT INTO memory_versions (
                memory_id,
                version_number,
                summary,
                content,
                change_kind,
                change_reason,
                created_by,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "memory-test",
                1,
                "Preferencia de prueba.",
                "Adrián prefiere respuestas claras.",
                "created",
                None,
                "user",
                created_at,
            ),
        )

    database.initialize_database()

    with database.database_connection() as connection:
        memory = connection.execute(
            """
            SELECT
                memory_type,
                scope_type,
                current_version
            FROM memories
            WHERE memory_id = ?
            """,
            ("memory-test",),
        ).fetchone()

        version = connection.execute(
            """
            SELECT summary, content
            FROM memory_versions
            WHERE memory_id = ?
              AND version_number = 1
            """,
            ("memory-test",),
        ).fetchone()

    assert memory is not None
    assert memory["memory_type"] == "semantic"
    assert memory["scope_type"] == "personal"
    assert memory["current_version"] == 1

    assert version is not None
    assert version["summary"] == (
        "Preferencia de prueba."
    )
    assert version["content"] == (
        "Adrián prefiere respuestas claras."
    )


def test_rejects_invalid_project_memory_scope(
    memory_database,
) -> None:
    created_at = (
        "2026-09-29T00:00:00+00:00"
    )

    with pytest.raises(sqlite3.IntegrityError):
        with database.database_connection() as connection:
            connection.execute(
                """
                INSERT INTO memories (
                    memory_id,
                    memory_type,
                    scope_type,
                    project_id,
                    source_type,
                    confidence,
                    sensitivity,
                    confirmation_status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "invalid-memory",
                    "semantic",
                    "project",
                    None,
                    "user",
                    1.0,
                    "standard",
                    "confirmed",
                    created_at,
                    created_at,
                ),
            )