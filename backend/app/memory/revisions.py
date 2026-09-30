import sqlite3
from datetime import datetime, timezone
from typing import cast

from .. import database
from .errors import (
    MemoryExpiredError,
    MemoryInactiveError,
    MemoryNotFoundError,
)
from .models import (
    MemoryChangeKind,
    MemoryCreatedBy,
    MemoryRecord,
    MemoryVersionRecord,
)
from .store import (
    MAX_MEMORY_CONTENT_LENGTH,
    MAX_MEMORY_SUMMARY_LENGTH,
    MEMORY_CREATED_BY_VALUES,
    get_memory_record,
)


MAX_MEMORY_CHANGE_REASON_LENGTH = 500
MAX_MEMORY_VERSION_LIST_LIMIT = 100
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


def _normalize_required_text(
    value: object,
    *,
    field_name: str,
    maximum_length: int,
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto."
        )

    normalized_value = value.strip()

    if not (
        1
        <= len(normalized_value)
        <= maximum_length
    ):
        raise ValueError(
            f"{field_name} debe tener entre 1 y "
            f"{maximum_length} caracteres."
        )

    return normalized_value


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


def _version_row_to_record(
    row: sqlite3.Row,
) -> MemoryVersionRecord:
    return {
        "memory_id": str(row["memory_id"]),
        "version_number": int(
            row["version_number"]
        ),
        "summary": str(row["summary"]),
        "content": str(row["content"]),
        "change_kind": cast(
            MemoryChangeKind,
            str(row["change_kind"]),
        ),
        "change_reason": (
            str(row["change_reason"])
            if row["change_reason"] is not None
            else None
        ),
        "created_by": cast(
            MemoryCreatedBy,
            str(row["created_by"]),
        ),
        "created_at": str(row["created_at"]),
    }


def correct_memory_record(
    memory_id: str,
    *,
    summary: str | None = None,
    content: str | None = None,
    reason: str,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    normalized_memory_id = _normalize_memory_id(
        memory_id
    )

    if summary is None and content is None:
        raise ValueError(
            "La corrección debe modificar summary, "
            "content o ambos."
        )

    normalized_summary = None

    if summary is not None:
        normalized_summary = (
            _normalize_required_text(
                summary,
                field_name="summary",
                maximum_length=(
                    MAX_MEMORY_SUMMARY_LENGTH
                ),
            )
        )

    normalized_content = None

    if content is not None:
        normalized_content = (
            _normalize_required_text(
                content,
                field_name="content",
                maximum_length=(
                    MAX_MEMORY_CONTENT_LENGTH
                ),
            )
        )

    normalized_reason = _normalize_required_text(
        reason,
        field_name="reason",
        maximum_length=(
            MAX_MEMORY_CHANGE_REASON_LENGTH
        ),
    )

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
                m.current_version,
                m.is_active,
                m.expires_at,
                v.summary,
                v.content
            FROM memories AS m
            INNER JOIN memory_versions AS v
                ON v.memory_id = m.memory_id
               AND v.version_number = (
                   m.current_version
               )
            WHERE m.memory_id = ?
            """,
            (normalized_memory_id,),
        ).fetchone()

        if current_row is None:
            raise MemoryNotFoundError(
                "La memoria solicitada no existe."
            )

        if not bool(current_row["is_active"]):
            raise MemoryInactiveError(
                "No se puede corregir una memoria "
                "desactivada."
            )

        if _is_expired(
            current_row["expires_at"],
            now=now,
        ):
            raise MemoryExpiredError(
                "No se puede corregir una memoria "
                "expirada."
            )

        current_version = int(
            current_row["current_version"]
        )

        next_version = current_version + 1

        next_summary = (
            normalized_summary
            if normalized_summary is not None
            else str(current_row["summary"])
        )

        next_content = (
            normalized_content
            if normalized_content is not None
            else str(current_row["content"])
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
            VALUES (
                ?, ?, ?, ?, 'corrected', ?, ?, ?
            )
            """,
            (
                normalized_memory_id,
                next_version,
                next_summary,
                next_content,
                normalized_reason,
                normalized_created_by,
                timestamp,
            ),
        )

        update_result = connection.execute(
            """
            UPDATE memories
            SET
                current_version = ?,
                updated_at = ?
            WHERE memory_id = ?
              AND current_version = ?
            """,
            (
                next_version,
                timestamp,
                normalized_memory_id,
                current_version,
            ),
        )

        if update_result.rowcount != 1:
            raise RuntimeError(
                "La memoria cambió mientras se "
                "intentaba corregir."
            )

    corrected_memory = get_memory_record(
        normalized_memory_id,
        active_only=False,
        include_expired=True,
    )

    if corrected_memory is None:
        raise RuntimeError(
            "La memoria fue corregida pero no pudo "
            "recuperarse."
        )

    return corrected_memory


def list_memory_versions(
    memory_id: str,
    *,
    limit: int = 50,
) -> list[MemoryVersionRecord]:
    normalized_memory_id = _normalize_memory_id(
        memory_id
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1
        <= limit
        <= MAX_MEMORY_VERSION_LIST_LIMIT
    ):
        raise ValueError(
            "limit debe ser un entero entre 1 y 100."
        )

    with database.database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                memory_id,
                version_number,
                summary,
                content,
                change_kind,
                change_reason,
                created_by,
                created_at
            FROM memory_versions
            WHERE memory_id = ?
            ORDER BY version_number DESC
            LIMIT ?
            """,
            (
                normalized_memory_id,
                limit,
            ),
        ).fetchall()

    return [
        _version_row_to_record(row)
        for row in rows
    ]