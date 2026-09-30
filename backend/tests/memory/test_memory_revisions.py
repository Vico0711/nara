import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest

from app import database
from app.memory.errors import (
    MemoryExpiredError,
    MemoryInactiveError,
    MemoryNotFoundError,
)
from app.memory.revisions import (
    correct_memory_record,
    list_memory_versions,
)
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
        tmp_path / "nara-memory-revisions-test.db",
    )

    database.initialize_database()

    yield


def test_corrects_memory_with_new_version(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia inicial",
        content=(
            "Adrián prefiere interfaces claras."
        ),
        source_type="conversation",
    )

    corrected = correct_memory_record(
        memory["memory_id"],
        summary="Preferencia corregida",
        content=(
            "Adrián prefiere interfaces oscuras."
        ),
        reason=(
            "El usuario corrigió la preferencia."
        ),
        created_by="user",
    )

    assert corrected["current_version"] == 2
    assert corrected["version_number"] == 2
    assert corrected["summary"] == (
        "Preferencia corregida"
    )
    assert corrected["content"] == (
        "Adrián prefiere interfaces oscuras."
    )
    assert corrected["change_kind"] == "corrected"
    assert corrected["change_reason"] == (
        "El usuario corrigió la preferencia."
    )

    versions = list_memory_versions(
        memory["memory_id"]
    )

    assert [
        version["version_number"]
        for version in versions
    ] == [2, 1]

    assert versions[0]["summary"] == (
        "Preferencia corregida"
    )
    assert versions[1]["summary"] == (
        "Preferencia inicial"
    )
    assert versions[1]["change_kind"] == "created"
    assert versions[1]["change_reason"] is None


def test_correction_preserves_unchanged_fields(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Resumen original",
        content="Contenido original.",
        source_type="conversation",
    )

    first_correction = correct_memory_record(
        memory["memory_id"],
        summary="Resumen corregido",
        reason="Corrección del resumen.",
        created_by="nara",
    )

    second_correction = correct_memory_record(
        memory["memory_id"],
        content="Contenido corregido.",
        reason="Corrección del contenido.",
        created_by="user",
    )

    assert first_correction["current_version"] == 2
    assert first_correction["summary"] == (
        "Resumen corregido"
    )
    assert first_correction["content"] == (
        "Contenido original."
    )

    assert second_correction["current_version"] == 3
    assert second_correction["summary"] == (
        "Resumen corregido"
    )
    assert second_correction["content"] == (
        "Contenido corregido."
    )

    versions = list_memory_versions(
        memory["memory_id"]
    )

    assert [
        version["version_number"]
        for version in versions
    ] == [3, 2, 1]


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "summary": None,
            "content": None,
            "reason": "Sin cambios.",
        },
        {
            "summary": "",
            "content": None,
            "reason": "Resumen vacío.",
        },
        {
            "summary": None,
            "content": "",
            "reason": "Contenido vacío.",
        },
        {
            "summary": "Resumen válido",
            "content": None,
            "reason": "",
        },
    ),
)
def test_rejects_invalid_correction(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Resumen inicial",
        content="Contenido inicial.",
        source_type="test",
    )

    with pytest.raises(ValueError):
        correct_memory_record(
            memory["memory_id"],
            **arguments,
        )

    versions = list_memory_versions(
        memory["memory_id"]
    )

    assert len(versions) == 1
    assert versions[0]["version_number"] == 1


def test_rejects_unavailable_memory_correction(
    isolated_memory_database,
) -> None:
    inactive_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria inactiva",
        content="Contenido inactivo.",
        source_type="test",
    )

    expired_memory = create_memory_record(
        memory_type="episodic",
        scope_type="personal",
        summary="Memoria expirada",
        content="Contenido expirado.",
        source_type="test",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=1)
        ),
    )

    deactivated_at = datetime.now(
        timezone.utc
    ).isoformat()

    expired_at = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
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
                inactive_memory["memory_id"],
            ),
        )

        connection.execute(
            """
            UPDATE memories
            SET expires_at = ?
            WHERE memory_id = ?
            """,
            (
                expired_at,
                expired_memory["memory_id"],
            ),
        )

    with pytest.raises(MemoryNotFoundError):
        correct_memory_record(
            str(uuid4()),
            summary="No existe",
            reason="Prueba.",
        )

    with pytest.raises(MemoryInactiveError):
        correct_memory_record(
            inactive_memory["memory_id"],
            summary="No debe cambiar",
            reason="Prueba.",
        )

    with pytest.raises(MemoryExpiredError):
        correct_memory_record(
            expired_memory["memory_id"],
            summary="No debe cambiar",
            reason="Prueba.",
        )


def test_correction_is_atomic(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Resumen inicial",
        content="Contenido inicial.",
        source_type="test",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_memory_revision
            BEFORE UPDATE OF current_version
            ON memories
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'forced revision failure'
                );
            END;
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        correct_memory_record(
            memory["memory_id"],
            summary="Resumen que debe fallar",
            reason="Prueba de atomicidad.",
        )

    versions = list_memory_versions(
        memory["memory_id"]
    )

    assert len(versions) == 1
    assert versions[0]["version_number"] == 1

    with database.database_connection() as connection:
        current_version = connection.execute(
            """
            SELECT current_version
            FROM memories
            WHERE memory_id = ?
            """,
            (memory["memory_id"],),
        ).fetchone()["current_version"]

    assert current_version == 1


@pytest.mark.parametrize(
    "limit",
    (
        0,
        101,
        True,
    ),
)
def test_version_history_validates_limit(
    isolated_memory_database,
    limit: Any,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Resumen inicial",
        content="Contenido inicial.",
        source_type="test",
    )

    with pytest.raises(ValueError):
        list_memory_versions(
            memory["memory_id"],
            limit=limit,
        )