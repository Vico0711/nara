import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from app import database


@pytest.fixture
def isolated_database(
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
        tmp_path / "nara-test.db",
    )

    database.initialize_database()


def insert_audit_event(
    *,
    event_type: str,
    outcome: str,
    source: str,
    created_at: datetime,
    details: dict[str, Any] | None = None,
    raw_details: str | None = None,
) -> None:
    details_json = raw_details

    if details is not None:
        details_json = json.dumps(
            details,
            ensure_ascii=False,
            sort_keys=True,
        )

    with database.database_connection() as connection:
        connection.execute(
            """
            INSERT INTO audit_events (
                event_type,
                outcome,
                source,
                details_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                event_type,
                outcome,
                source,
                details_json,
                created_at.isoformat(),
            ),
        )


def test_get_recent_audit_failures_filters_and_orders(
    isolated_database,
) -> None:
    now = datetime.now(timezone.utc)

    insert_audit_event(
        event_type="old.failure",
        outcome="failure",
        source="test",
        created_at=now - timedelta(days=2),
    )
    insert_audit_event(
        event_type="recent.success",
        outcome="success",
        source="test",
        created_at=now - timedelta(minutes=3),
    )
    insert_audit_event(
        event_type="tool.runtime_completed",
        outcome="failure",
        source="tool_runtime",
        created_at=now - timedelta(minutes=2),
        details={
            "tool_name": "system.inspect_gpu",
            "status": "failure",
        },
    )
    insert_audit_event(
        event_type="watchdog.core_unavailable",
        outcome="failure",
        source="nara-watchdog",
        created_at=now - timedelta(minutes=1),
        details={
            "current_state": "offline",
            "probe_detail": "connection_failed",
        },
    )

    total, events = database.get_recent_audit_failures(
        now - timedelta(hours=24)
    )

    assert total == 2
    assert [
        event["event_type"]
        for event in events
    ] == [
        "watchdog.core_unavailable",
        "tool.runtime_completed",
    ]
    assert events[0]["details"] == {
        "current_state": "offline",
        "probe_detail": "connection_failed",
    }
    assert events[1]["details"]["tool_name"] == (
        "system.inspect_gpu"
    )


def test_get_recent_audit_failures_applies_limit(
    isolated_database,
) -> None:
    now = datetime.now(timezone.utc)

    for index in range(3):
        insert_audit_event(
            event_type=f"test.failure_{index}",
            outcome="failure",
            source="test",
            created_at=now - timedelta(minutes=index),
        )

    total, events = database.get_recent_audit_failures(
        now - timedelta(hours=1),
        limit=2,
    )

    assert total == 3
    assert len(events) == 2
    assert events[0]["event_type"] == "test.failure_0"
    assert events[1]["event_type"] == "test.failure_1"


def test_get_recent_audit_failures_handles_invalid_details(
    isolated_database,
) -> None:
    now = datetime.now(timezone.utc)

    insert_audit_event(
        event_type="test.invalid_details",
        outcome="failure",
        source="test",
        created_at=now,
        raw_details="{invalid-json",
    )

    total, events = database.get_recent_audit_failures(
        now - timedelta(minutes=1)
    )

    assert total == 1
    assert events[0]["details"] == {}


def test_get_recent_audit_failures_validates_arguments(
    isolated_database,
) -> None:
    with pytest.raises(
        ValueError,
        match="zona horaria",
    ):
        database.get_recent_audit_failures(
            datetime.now(),
        )

    with pytest.raises(
        ValueError,
        match="entre 1 y 100",
    ):
        database.get_recent_audit_failures(
            datetime.now(timezone.utc),
            limit=0,
        )

    with pytest.raises(
        ValueError,
        match="entre 1 y 100",
    ):
        database.get_recent_audit_failures(
            datetime.now(timezone.utc),
            limit=True,
        )


def test_initializes_current_schema(
    isolated_database,
) -> None:
    schema_version, audit_event_count = (
        database.get_database_status()
    )

    assert schema_version == 6
    assert audit_event_count == 0

    with database.database_connection() as connection:
        project_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'projects'
            """
        ).fetchone()
        project_columns = connection.execute(
            "PRAGMA table_info(projects)"
        ).fetchall()
        project_index = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name = 'idx_projects_active_name'
            """
        ).fetchone()

        note_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'notes'
            """
        ).fetchone()
        note_columns = connection.execute(
            "PRAGMA table_info(notes)"
        ).fetchall()
        note_index = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name = 'idx_notes_active_updated_at'
            """
        ).fetchone()

    assert project_table is not None
    assert project_table["name"] == "projects"
    assert {
        str(row["name"])
        for row in project_columns
    } == {
        "project_id",
        "name",
        "root_id",
        "relative_path",
        "description",
        "is_active",
        "created_at",
        "updated_at",
    }
    assert project_index is not None
    assert (
        project_index["name"]
        == "idx_projects_active_name"
    )

    assert note_table is not None
    assert note_table["name"] == "notes"
    assert {
        str(row["name"])
        for row in note_columns
    } == {
        "note_id",
        "title",
        "content",
        "is_active",
        "created_at",
        "updated_at",
    }
    assert note_index is not None
    assert (
        note_index["name"]
        == "idx_notes_active_updated_at"
    )


def test_database_initialization_is_idempotent(
    isolated_database,
) -> None:
    with database.database_connection() as connection:
        connection.execute(
            """
            INSERT INTO projects (
                project_id,
                name,
                root_id,
                relative_path,
                description,
                is_active,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "project-test",
                "NARA",
                "desktop",
                "nara",
                "Proyecto de prueba.",
                1,
                "2026-09-17T00:00:00+00:00",
                "2026-09-17T00:00:00+00:00",
            ),
        )

    database.initialize_database()

    with database.database_connection() as connection:
        row = connection.execute(
            """
            SELECT name, relative_path
            FROM projects
            WHERE project_id = ?
            """,
            ("project-test",),
        ).fetchone()

    assert row is not None
    assert row["name"] == "NARA"
    assert row["relative_path"] == "nara"


def test_upgrades_version_one_database(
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
        tmp_path / "nara-version-one.db",
    )

    with sqlite3.connect(
        database.DATABASE_PATH
    ) as connection:
        connection.execute(
            """
            CREATE TABLE schema_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO schema_metadata (
                key,
                value
            )
            VALUES ('schema_version', '1')
            """
        )

    database.initialize_database()

    schema_version, audit_event_count = (
        database.get_database_status()
    )

    with database.database_connection() as connection:
        project_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'projects'
            """
        ).fetchone()
        note_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'notes'
            """
        ).fetchone()

    assert schema_version == 6
    assert audit_event_count == 0
    assert project_table is not None
    assert project_table["name"] == "projects"
    assert note_table is not None
    assert note_table["name"] == "notes"


def test_upgrades_version_two_database(
    isolated_database,
) -> None:
    project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
        description="Proyecto conservado durante la migración.",
    )

    with database.database_connection() as connection:
        connection.execute("DROP TABLE notes")
        connection.execute(
            """
            UPDATE schema_metadata
            SET value = '2'
            WHERE key = 'schema_version'
            """
        )

    database.initialize_database()

    schema_version, audit_event_count = (
        database.get_database_status()
    )

    with database.database_connection() as connection:
        note_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'notes'
            """
        ).fetchone()

    assert schema_version == 6
    assert audit_event_count == 0
    assert note_table is not None
    assert note_table["name"] == "notes"
    assert (
        database.get_project_record(project["project_id"])
        == project
    )


def test_creates_and_gets_project_record(
    isolated_database,
) -> None:
    created = database.create_project_record(
        name="  NARA  ",
        root_id=" desktop ",
        relative_path=" nara ",
        description="  Asistente local.  ",
    )

    assert created["project_id"]
    assert created["name"] == "NARA"
    assert created["root_id"] == "desktop"
    assert created["relative_path"] == "nara"
    assert created["description"] == (
        "Asistente local."
    )
    assert created["is_active"] is True
    assert created["created_at"]
    assert created["updated_at"]

    recovered = database.get_project_record(
        created["project_id"]
    )

    assert recovered == created


def test_rejects_duplicate_project_path(
    isolated_database,
) -> None:
    database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    with pytest.raises(
        ValueError,
        match="Ya existe un proyecto",
    ):
        database.create_project_record(
            name="NARA duplicado",
            root_id="desktop",
            relative_path="nara",
        )


def test_lists_active_projects_in_name_order(
    isolated_database,
) -> None:
    inactive = database.create_project_record(
        name="Proyecto inactivo",
        root_id="desktop",
        relative_path="inactivo",
    )
    database.create_project_record(
        name="Zeta",
        root_id="desktop",
        relative_path="zeta",
    )
    database.create_project_record(
        name="Ábaco",
        root_id="desktop",
        relative_path="abaco",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE projects
            SET is_active = 0
            WHERE project_id = ?
            """,
            (inactive["project_id"],),
        )

    active_projects = (
        database.list_project_records()
    )
    all_projects = database.list_project_records(
        active_only=False
    )

    assert [
        project["name"]
        for project in active_projects
    ] == [
        "Zeta",
        "Ábaco",
    ]
    assert len(all_projects) == 3
    assert {
        project["name"]
        for project in all_projects
    } == {
        "Proyecto inactivo",
        "Zeta",
        "Ábaco",
    }


def test_project_record_validates_arguments(
    isolated_database,
) -> None:
    with pytest.raises(
        ValueError,
        match="nombre del proyecto",
    ):
        database.create_project_record(
            name=" ",
            root_id="desktop",
            relative_path="nara",
        )

    with pytest.raises(
        ValueError,
        match="identificador de raíz",
    ):
        database.create_project_record(
            name="NARA",
            root_id=" ",
            relative_path="nara",
        )

    with pytest.raises(
        ValueError,
        match="ruta relativa",
    ):
        database.create_project_record(
            name="NARA",
            root_id="desktop",
            relative_path=" ",
        )

    with pytest.raises(
        ValueError,
        match="active_only",
    ):
        database.list_project_records(
            active_only=1,  # type: ignore[arg-type]
        )

    assert (
        database.get_project_record(
            "proyecto-inexistente"
        )
        is None
    )


def test_creates_and_gets_note_record(
    isolated_database,
) -> None:
    created = database.create_note_record(
        title="  Próximo paso  ",
        content="  Implementar notes.create.  ",
    )

    assert created["note_id"]
    assert created["title"] == "Próximo paso"
    assert created["content"] == (
        "Implementar notes.create."
    )
    assert created["is_active"] is True
    assert created["created_at"]
    assert created["updated_at"]

    recovered = database.get_note_record(
        created["note_id"]
    )

    assert recovered == created


def test_lists_active_notes_by_recent_update(
    isolated_database,
) -> None:
    old_note = database.create_note_record(
        title="Nota antigua",
        content="Contenido antiguo.",
    )
    inactive_note = database.create_note_record(
        title="Nota inactiva",
        content="Contenido inactivo.",
    )
    new_note = database.create_note_record(
        title="Nota reciente",
        content="Contenido reciente.",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE notes
            SET updated_at = ?
            WHERE note_id = ?
            """,
            (
                "2026-09-17T00:00:00+00:00",
                old_note["note_id"],
            ),
        )
        connection.execute(
            """
            UPDATE notes
            SET is_active = 0,
                updated_at = ?
            WHERE note_id = ?
            """,
            (
                "2026-09-17T01:00:00+00:00",
                inactive_note["note_id"],
            ),
        )
        connection.execute(
            """
            UPDATE notes
            SET updated_at = ?
            WHERE note_id = ?
            """,
            (
                "2026-09-17T02:00:00+00:00",
                new_note["note_id"],
            ),
        )

    active_notes = database.list_note_records()
    limited_notes = database.list_note_records(
        active_only=False,
        limit=2,
    )

    assert [
        note["title"]
        for note in active_notes
    ] == [
        "Nota reciente",
        "Nota antigua",
    ]
    assert [
        note["title"]
        for note in limited_notes
    ] == [
        "Nota reciente",
        "Nota inactiva",
    ]
    assert (
        database.get_note_record(
            inactive_note["note_id"]
        )
        is None
    )
    assert database.get_note_record(
        inactive_note["note_id"],
        active_only=False,
    )["is_active"] is False


def test_note_record_validates_arguments(
    isolated_database,
) -> None:
    with pytest.raises(
        ValueError,
        match="título de la nota",
    ):
        database.create_note_record(
            title=" ",
            content="Contenido válido.",
        )

    with pytest.raises(
        ValueError,
        match="título de la nota",
    ):
        database.create_note_record(
            title="x" * 121,
            content="Contenido válido.",
        )

    with pytest.raises(
        ValueError,
        match="contenido de la nota",
    ):
        database.create_note_record(
            title="Título válido",
            content=" ",
        )

    with pytest.raises(
        ValueError,
        match="contenido de la nota",
    ):
        database.create_note_record(
            title="Título válido",
            content="x" * 4001,
        )

    with pytest.raises(
        ValueError,
        match="active_only",
    ):
        database.list_note_records(
            active_only=1,  # type: ignore[arg-type]
        )

    with pytest.raises(
        ValueError,
        match="entre 1 y 100",
    ):
        database.list_note_records(limit=0)

    with pytest.raises(
        ValueError,
        match="entre 1 y 100",
    ):
        database.list_note_records(limit=True)

    assert (
        database.get_note_record("nota-inexistente")
        is None
    )
