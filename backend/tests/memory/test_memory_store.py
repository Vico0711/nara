import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest

from app import database
from app.memory.store import (
    create_memory_record,
    get_memory_record,
    list_memory_records,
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
        tmp_path / "nara-memory-test.db",
    )

    database.initialize_database()

    yield


def test_creates_memory_and_initial_version(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de interfaz",
        content=(
            "Adrián prefiere interfaces oscuras "
            "y con poco ruido visual."
        ),
        source_type="conversation",
        source_reference="conversation:test",
        topic="interfaz",
        confidence=0.9,
    )

    assert memory["memory_type"] == "semantic"
    assert memory["scope_type"] == "personal"
    assert memory["project_id"] is None
    assert memory["summary"] == (
        "Preferencia de interfaz"
    )
    assert memory["current_version"] == 1
    assert memory["version_number"] == 1
    assert memory["change_kind"] == "created"
    assert memory["created_by"] == "user"
    assert memory["is_active"] is True

    with database.database_connection() as connection:
        memory_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM memories
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()[0]

        version_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM memory_versions
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()[0]

    assert memory_count == 1
    assert version_count == 1


def test_creates_project_scoped_memory(
    isolated_memory_database,
) -> None:
    project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Inicio de la Fase 2",
        content=(
            "Se inició la implementación del núcleo "
            "persistente de memoria avanzada."
        ),
        source_type="development_session",
        topic="fase 2",
        confidence=1.0,
        created_by="nara",
    )

    recovered = get_memory_record(
        memory["memory_id"]
    )

    assert recovered == memory
    assert recovered["project_id"] == (
        project["project_id"]
    )
    assert recovered["created_by"] == "nara"


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "scope_type": "project",
            "project_id": None,
        },
        {
            "scope_type": "personal",
            "project_id": "project-not-allowed",
        },
        {
            "scope_type": "project",
            "project_id": str(uuid4()),
        },
    ),
)
def test_rejects_invalid_project_scope(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        create_memory_record(
            memory_type="semantic",
            summary="Memoria inválida",
            content="Contenido de prueba.",
            source_type="test",
            **arguments,
        )


def test_sensitive_memory_requires_confirmation(
    isolated_memory_database,
) -> None:
    with pytest.raises(
        ValueError,
        match="confirmación",
    ):
        create_memory_record(
            memory_type="semantic",
            scope_type="personal",
            summary="Dato sensible",
            content="Contenido sensible de prueba.",
            source_type="conversation",
            sensitivity="sensitive",
            confirmation_status="not_required",
        )

    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Dato sensible autorizado",
        content=(
            "Contenido sensible autorizado "
            "para la prueba."
        ),
        source_type="conversation",
        sensitivity="sensitive",
        confirmation_status="confirmed",
    )

    assert memory["sensitivity"] == "sensitive"
    assert (
        memory["confirmation_status"]
        == "confirmed"
    )


def test_gets_memory_with_visibility_controls(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="episodic",
        scope_type="personal",
        summary="Recuerdo temporal",
        content="Contenido temporal.",
        source_type="test",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=1)
        ),
    )

    past_timestamp = (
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
                past_timestamp,
                memory["memory_id"],
            ),
        )

    assert (
        get_memory_record(memory["memory_id"])
        is None
    )

    expired_memory = get_memory_record(
        memory["memory_id"],
        include_expired=True,
    )

    assert expired_memory is not None

    deactivated_at = datetime.now(
        timezone.utc
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE memories
            SET
                is_active = 0,
                deactivated_at = ?,
                updated_at = ?
            WHERE memory_id = ?
            """,
            (
                deactivated_at,
                deactivated_at,
                memory["memory_id"],
            ),
        )

    assert (
        get_memory_record(
            memory["memory_id"],
            include_expired=True,
        )
        is None
    )

    inactive_memory = get_memory_record(
        memory["memory_id"],
        active_only=False,
        include_expired=True,
    )

    assert inactive_memory is not None
    assert inactive_memory["is_active"] is False

    assert list_memory_records() == []


def test_lists_memories_with_filters(
    isolated_memory_database,
) -> None:
    project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    personal_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia personal",
        content="Contenido semántico.",
        source_type="conversation",
        topic="Preferencias",
    )

    project_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Evento del proyecto",
        content="Contenido episódico.",
        source_type="development_session",
        topic="Fase 2",
    )

    global_memory = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento general",
        content="Contenido procedimental.",
        source_type="system",
        topic="Operación",
        created_by="system",
    )

    all_memories = list_memory_records()

    assert {
        memory["memory_id"]
        for memory in all_memories
    } == {
        personal_memory["memory_id"],
        project_memory["memory_id"],
        global_memory["memory_id"],
    }

    assert list_memory_records(
        memory_type="semantic",
    ) == [personal_memory]

    assert list_memory_records(
        project_id=project["project_id"],
    ) == [project_memory]

    assert list_memory_records(
        topic="preferencias",
    ) == [personal_memory]

    assert list_memory_records(
        scope_type="global",
        memory_type="procedural",
    ) == [global_memory]


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "active_only": "yes",
        },
        {
            "include_expired": 1,
        },
        {
            "limit": 0,
        },
        {
            "memory_type": "working",
        },
    ),
)
def test_rejects_invalid_list_arguments(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        list_memory_records(**arguments)


def test_create_is_atomic_when_version_insert_fails(
    isolated_memory_database,
) -> None:
    with database.database_connection() as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_memory_version
            BEFORE INSERT ON memory_versions
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'forced version failure'
                );
            END;
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        create_memory_record(
            memory_type="semantic",
            scope_type="personal",
            summary="Creación interrumpida",
            content="Este contenido no debe persistir.",
            source_type="test",
        )

    with database.database_connection() as connection:
        memory_count = connection.execute(
            "SELECT COUNT(*) FROM memories"
        ).fetchone()[0]

        version_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM memory_versions
            """
        ).fetchone()[0]

    assert memory_count == 0
    assert version_count == 0