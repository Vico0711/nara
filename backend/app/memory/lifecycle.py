import sqlite3
from datetime import datetime, timezone
from typing import cast
from uuid import uuid4

from .. import database
from .errors import (
    MemoryAlreadyActiveError,
    MemoryExpiredError,
    MemoryInactiveError,
    MemoryNotFoundError,
)
from .models import (
    MemoryCreatedBy,
    MemoryLifecycleEventRecord,
    MemoryLifecycleEventType,
    MemoryRecord,
)
from .store import (
    MEMORY_CREATED_BY_VALUES,
    get_memory_record,
)


MAX_MEMORY_LIFECYCLE_REASON_LENGTH = 500
MAX_MEMORY_LIFECYCLE_LIST_LIMIT = 100
MAX_MEMORY_ID_LENGTH = 128


def _normalize_memory_id(
    memory_id: object,
) -> str:
    if not isinstance(memory_id, str):
        raise ValueError(
            "memory_id debe ser texto."
        )

    normalized_memory_id = memory_id.strip()

    if not (
        1
        <= len(normalized_memory_id)
        <= MAX_MEMORY_ID_LENGTH
    ):
        raise ValueError(
            "memory_id no es válido."
        )

    return normalized_memory_id


def _normalize_reason(
    reason: object,
) -> str:
    if not isinstance(reason, str):
        raise ValueError(
            "reason debe ser texto."
        )

    normalized_reason = reason.strip()

    if not (
        1
        <= len(normalized_reason)
        <= MAX_MEMORY_LIFECYCLE_REASON_LENGTH
    ):
        raise ValueError(
            "reason debe tener entre 1 y "
            "500 caracteres."
        )

    return normalized_reason


def _normalize_created_by(
    created_by: object,
) -> str:
    if not isinstance(created_by, str):
        raise ValueError(
            "created_by debe ser texto."
        )

    normalized_created_by = (
        created_by.strip().lower()
    )

    if (
        normalized_created_by
        not in MEMORY_CREATED_BY_VALUES
    ):
        raise ValueError(
            "created_by debe ser user, nara "
            "o system."
        )

    return normalized_created_by


def _is_expired(
    expires_at: object,
    *,
    now: datetime,
) -> bool:
    if expires_at is None:
        return False

    try:
        expiration = datetime.fromisoformat(
            str(expires_at)
        )
    except ValueError as error:
        raise RuntimeError(
            "La memoria contiene una fecha de "
            "expiración inválida."
        ) from error

    if (
        expiration.tzinfo is None
        or expiration.utcoffset() is None
    ):
        raise RuntimeError(
            "La memoria contiene una fecha de "
            "expiración sin zona horaria."
        )

    return expiration.astimezone(
        timezone.utc
    ) <= now


def _lifecycle_row_to_record(
    row: sqlite3.Row,
) -> MemoryLifecycleEventRecord:
    return {
        "event_id": str(row["event_id"]),
        "memory_id": str(row["memory_id"]),
        "event_type": cast(
            MemoryLifecycleEventType,
            str(row["event_type"]),
        ),
        "reason": str(row["reason"]),
        "created_by": cast(
            MemoryCreatedBy,
            str(row["created_by"]),
        ),
        "created_at": str(row["created_at"]),
    }


def _recover_mutated_memory(
    memory_id: str,
) -> MemoryRecord:
    memory = get_memory_record(
        memory_id,
        active_only=False,
        include_expired=True,
    )

    if memory is None:
        raise RuntimeError(
            "La memoria fue modificada pero no pudo "
            "recuperarse."
        )

    return memory


def deactivate_memory_record(
    memory_id: str,
    *,
    reason: str,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    normalized_memory_id = _normalize_memory_id(
        memory_id
    )

    normalized_reason = _normalize_reason(reason)

    normalized_created_by = (
        _normalize_created_by(created_by)
    )

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        current_row = connection.execute(
            """
            SELECT is_active
            FROM memories
            WHERE memory_id = ?
            """,
            (normalized_memory_id,),
        ).fetchone()

        if current_row is None:
            raise MemoryNotFoundError(
                "La memoria solicitada no existe."
            )

        if not bool(current_row["is_active"]):
            raise MemoryInactiveError(
                "La memoria ya está desactivada."
            )

        update_result = connection.execute(
            """
            UPDATE memories
            SET
                is_active = 0,
                deactivated_at = ?,
                updated_at = ?
            WHERE memory_id = ?
              AND is_active = 1
            """,
            (
                timestamp,
                timestamp,
                normalized_memory_id,
            ),
        )

        if update_result.rowcount != 1:
            raise RuntimeError(
                "La memoria cambió mientras se "
                "intentaba desactivar."
            )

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
            VALUES (
                ?, ?, 'deactivated', ?, ?, ?
            )
            """,
            (
                str(uuid4()),
                normalized_memory_id,
                normalized_reason,
                normalized_created_by,
                timestamp,
            ),
        )

    return _recover_mutated_memory(
        normalized_memory_id
    )


def restore_memory_record(
    memory_id: str,
    *,
    reason: str,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    normalized_memory_id = _normalize_memory_id(
        memory_id
    )

    normalized_reason = _normalize_reason(reason)

    normalized_created_by = (
        _normalize_created_by(created_by)
    )

    now = datetime.now(timezone.utc)
    timestamp = now.isoformat()

    with database.database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        current_row = connection.execute(
            """
            SELECT
                is_active,
                expires_at
            FROM memories
            WHERE memory_id = ?
            """,
            (normalized_memory_id,),
        ).fetchone()

        if current_row is None:
            raise MemoryNotFoundError(
                "La memoria solicitada no existe."
            )

        if bool(current_row["is_active"]):
            raise MemoryAlreadyActiveError(
                "La memoria ya está activa."
            )

        if _is_expired(
            current_row["expires_at"],
            now=now,
        ):
            raise MemoryExpiredError(
                "No se puede restaurar una memoria "
                "expirada."
            )

        update_result = connection.execute(
            """
            UPDATE memories
            SET
                is_active = 1,
                deactivated_at = NULL,
                updated_at = ?
            WHERE memory_id = ?
              AND is_active = 0
            """,
            (
                timestamp,
                normalized_memory_id,
            ),
        )

        if update_result.rowcount != 1:
            raise RuntimeError(
                "La memoria cambió mientras se "
                "intentaba restaurar."
            )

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
            VALUES (
                ?, ?, 'restored', ?, ?, ?
            )
            """,
            (
                str(uuid4()),
                normalized_memory_id,
                normalized_reason,
                normalized_created_by,
                timestamp,
            ),
        )

    return _recover_mutated_memory(
        normalized_memory_id
    )


def list_memory_lifecycle_events(
    memory_id: str,
    *,
    limit: int = 50,
) -> list[MemoryLifecycleEventRecord]:
    normalized_memory_id = _normalize_memory_id(
        memory_id
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1
        <= limit
        <= MAX_MEMORY_LIFECYCLE_LIST_LIMIT
    ):
        raise ValueError(
            "limit debe ser un entero entre 1 y 100."
        )

    with database.database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                event_id,
                memory_id,
                event_type,
                reason,
                created_by,
                created_at
            FROM memory_lifecycle_events
            WHERE memory_id = ?
            ORDER BY
                created_at DESC,
                rowid DESC
            LIMIT ?
            """,
            (
                normalized_memory_id,
                limit,
            ),
        ).fetchall()

    return [
        _lifecycle_row_to_record(row)
        for row in rows
    ]