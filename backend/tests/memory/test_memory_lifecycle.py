import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest

from app import database
from app.memory.errors import (
    MemoryAlreadyActiveError,
    MemoryExpiredError,
    MemoryInactiveError,
    MemoryNotFoundError,
)
from app.memory.lifecycle import (
    deactivate_memory_record,
    list_memory_lifecycle_events,
    restore_memory_record,
)
from app.memory.store import (
    create_memory_record,
    get_memory_record,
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
        tmp_path / "nara-memory-lifecycle-test.db",
    )

    database.initialize_database()

    yield


def test_deactivates_memory_and_records_event(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia anterior",
        content="Contenido que será eliminado.",
        source_type="conversation",
    )

    deactivated = deactivate_memory_record(
        memory["memory_id"],
        reason=(
            "El usuario pidió eliminar el recuerdo."
        ),
        created_by="user",
    )

    assert deactivated["is_active"] is False
    assert deactivated["deactivated_at"] is not None

    assert (
        get_memory_record(memory["memory_id"])
        is None
    )

    recovered_internally = get_memory_record(
        memory["memory_id"],
        active_only=False,
        include_expired=True,
    )

    assert recovered_internally == deactivated

    events = list_memory_lifecycle_events(
        memory["memory_id"]
    )

    assert len(events) == 1
    assert events[0]["event_type"] == (
        "deactivated"
    )
    assert events[0]["reason"] == (
        "El usuario pidió eliminar el recuerdo."
    )
    assert events[0]["created_by"] == "user"


def test_restores_memory_and_preserves_history(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia recuperable",
        content="Contenido recuperable.",
        source_type="conversation",
    )

    deactivate_memory_record(
        memory["memory_id"],
        reason="Eliminación inicial.",
    )

    restored = restore_memory_record(
        memory["memory_id"],
        reason="El usuario revirtió la eliminación.",
        created_by="nara",
    )

    assert restored["is_active"] is True
    assert restored["deactivated_at"] is None

    assert (
        get_memory_record(memory["memory_id"])
        == restored
    )

    events = list_memory_lifecycle_events(
        memory["memory_id"]
    )

    assert [
        event["event_type"]
        for event in events
    ] == [
        "restored",
        "deactivated",
    ]

    assert events[0]["reason"] == (
        "El usuario revirtió la eliminación."
    )
    assert events[0]["created_by"] == "nara"


def test_rejects_invalid_lifecycle_transitions(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria activa",
        content="Contenido.",
        source_type="test",
    )

    with pytest.raises(
        MemoryNotFoundError
    ):
        deactivate_memory_record(
            str(uuid4()),
            reason="No existe.",
        )

    with pytest.raises(
        MemoryAlreadyActiveError
    ):
        restore_memory_record(
            memory["memory_id"],
            reason="Ya está activa.",
        )

    deactivate_memory_record(
        memory["memory_id"],
        reason="Primera eliminación.",
    )

    with pytest.raises(MemoryInactiveError):
        deactivate_memory_record(
            memory["memory_id"],
            reason="Segunda eliminación.",
        )

    events = list_memory_lifecycle_events(
        memory["memory_id"]
    )

    assert len(events) == 1


def test_rejects_restoration_of_expired_memory(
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

    deactivate_memory_record(
        memory["memory_id"],
        reason="Eliminación temporal.",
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
                memory["memory_id"],
            ),
        )

    with pytest.raises(MemoryExpiredError):
        restore_memory_record(
            memory["memory_id"],
            reason="No debe restaurarse.",
        )

    events = list_memory_lifecycle_events(
        memory["memory_id"]
    )

    assert [
        event["event_type"]
        for event in events
    ] == ["deactivated"]


def test_lifecycle_change_is_atomic(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria activa",
        content="Contenido activo.",
        source_type="test",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_lifecycle_event
            BEFORE INSERT
            ON memory_lifecycle_events
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'forced lifecycle failure'
                );
            END;
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        deactivate_memory_record(
            memory["memory_id"],
            reason="Esta operación debe fallar.",
        )

    recovered = get_memory_record(
        memory["memory_id"]
    )

    assert recovered is not None
    assert recovered["is_active"] is True
    assert recovered["deactivated_at"] is None

    assert list_memory_lifecycle_events(
        memory["memory_id"]
    ) == []


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "reason": "",
        },
        {
            "reason": " ",
        },
        {
            "reason": "Razón válida.",
            "created_by": "unknown",
        },
        {
            "reason": "x" * 501,
        },
    ),
)
def test_lifecycle_change_validates_arguments(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria de prueba",
        content="Contenido.",
        source_type="test",
    )

    with pytest.raises(ValueError):
        deactivate_memory_record(
            memory["memory_id"],
            **arguments,
        )

    recovered = get_memory_record(
        memory["memory_id"]
    )

    assert recovered is not None
    assert recovered["is_active"] is True


@pytest.mark.parametrize(
    "limit",
    (
        0,
        101,
        True,
    ),
)
def test_lifecycle_history_validates_limit(
    isolated_memory_database,
    limit: Any,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria de prueba",
        content="Contenido.",
        source_type="test",
    )

    with pytest.raises(ValueError):
        list_memory_lifecycle_events(
            memory["memory_id"],
            limit=limit,
        )