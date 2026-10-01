import sqlite3
from collections.abc import Collection
from datetime import datetime, timezone
from typing import cast
from uuid import uuid4

from .. import database
from .models import (
    MemoryChangeKind,
    MemoryConfirmationStatus,
    MemoryCreatedBy,
    MemoryRecord,
    MemoryScopeType,
    MemorySensitivity,
    MemoryType,
)


MAX_MEMORY_SUMMARY_LENGTH = 500
MAX_MEMORY_CONTENT_LENGTH = 8000
MAX_MEMORY_TOPIC_LENGTH = 120
MAX_MEMORY_SOURCE_TYPE_LENGTH = 40
MAX_MEMORY_SOURCE_REFERENCE_LENGTH = 500
MAX_MEMORY_PROJECT_ID_LENGTH = 128
MAX_MEMORY_LIST_LIMIT = 100

MEMORY_TYPES = frozenset(
    {
        "semantic",
        "episodic",
        "procedural",
    }
)

MEMORY_SCOPE_TYPES = frozenset(
    {
        "global",
        "personal",
        "project",
    }
)

MEMORY_SENSITIVITIES = frozenset(
    {
        "standard",
        "sensitive",
    }
)

MEMORY_CONFIRMATION_STATUSES = frozenset(
    {
        "not_required",
        "confirmed",
    }
)

MEMORY_CREATED_BY_VALUES = frozenset(
    {
        "user",
        "nara",
        "system",
    }
)


_MEMORY_SELECT_SQL = """
    SELECT
        m.memory_id,
        m.memory_type,
        m.scope_type,
        m.project_id,
        m.topic,
        m.source_type,
        m.source_reference,
        m.confidence,
        m.sensitivity,
        m.confirmation_status,
        m.expires_at,
        m.is_active,
        m.deactivated_at,
        m.current_version,
        m.created_at AS memory_created_at,
        m.updated_at AS memory_updated_at,
        v.version_number,
        v.summary,
        v.content,
        v.change_kind,
        v.change_reason,
        v.created_by,
        v.created_at AS version_created_at
    FROM memories AS m
    INNER JOIN memory_versions AS v
        ON v.memory_id = m.memory_id
       AND v.version_number = m.current_version
"""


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


def _normalize_optional_text(
    value: object | None,
    *,
    field_name: str,
    maximum_length: int,
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto o nulo."
        )

    normalized_value = value.strip()

    if not normalized_value:
        return None

    if len(normalized_value) > maximum_length:
        raise ValueError(
            f"{field_name} no puede superar "
            f"{maximum_length} caracteres."
        )

    return normalized_value


def _normalize_choice(
    value: object,
    *,
    field_name: str,
    allowed_values: Collection[str],
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto."
        )

    normalized_value = value.strip().lower()

    if normalized_value not in allowed_values:
        allowed_text = ", ".join(
            sorted(allowed_values)
        )

        raise ValueError(
            f"{field_name} debe ser uno de estos "
            f"valores: {allowed_text}."
        )

    return normalized_value


def _normalize_confidence(
    confidence: object,
) -> float:
    if (
        isinstance(confidence, bool)
        or not isinstance(
            confidence,
            (int, float),
        )
    ):
        raise ValueError(
            "confidence debe ser un número "
            "entre 0 y 1."
        )

    normalized_confidence = float(confidence)

    if not 0.0 <= normalized_confidence <= 1.0:
        raise ValueError(
            "confidence debe ser un número "
            "entre 0 y 1."
        )

    return normalized_confidence


def _normalize_expiration(
    expires_at: datetime | None,
    *,
    now: datetime,
) -> str | None:
    if expires_at is None:
        return None

    if (
        not isinstance(expires_at, datetime)
        or expires_at.tzinfo is None
        or expires_at.utcoffset() is None
    ):
        raise ValueError(
            "expires_at debe ser una fecha con "
            "zona horaria."
        )

    normalized_expiration = expires_at.astimezone(
        timezone.utc
    )

    if normalized_expiration <= now:
        raise ValueError(
            "expires_at debe indicar una fecha futura."
        )

    return normalized_expiration.isoformat()


def _validate_boolean(
    value: object,
    *,
    field_name: str,
) -> bool:
    if not isinstance(value, bool):
        raise ValueError(
            f"{field_name} debe ser un valor booleano."
        )

    return value


def _memory_row_to_record(
    row: sqlite3.Row,
) -> MemoryRecord:
    return {
        "memory_id": str(row["memory_id"]),
        "memory_type": cast(
            MemoryType,
            str(row["memory_type"]),
        ),
        "scope_type": cast(
            MemoryScopeType,
            str(row["scope_type"]),
        ),
        "project_id": (
            str(row["project_id"])
            if row["project_id"] is not None
            else None
        ),
        "topic": (
            str(row["topic"])
            if row["topic"] is not None
            else None
        ),
        "source_type": str(row["source_type"]),
        "source_reference": (
            str(row["source_reference"])
            if row["source_reference"] is not None
            else None
        ),
        "confidence": float(row["confidence"]),
        "sensitivity": cast(
            MemorySensitivity,
            str(row["sensitivity"]),
        ),
        "confirmation_status": cast(
            MemoryConfirmationStatus,
            str(row["confirmation_status"]),
        ),
        "expires_at": (
            str(row["expires_at"])
            if row["expires_at"] is not None
            else None
        ),
        "is_active": bool(row["is_active"]),
        "deactivated_at": (
            str(row["deactivated_at"])
            if row["deactivated_at"] is not None
            else None
        ),
        "current_version": int(
            row["current_version"]
        ),
        "created_at": str(
            row["memory_created_at"]
        ),
        "updated_at": str(
            row["memory_updated_at"]
        ),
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
        "version_created_at": str(
            row["version_created_at"]
        ),
    }


def create_memory_record(
    *,
    memory_type: MemoryType | str,
    scope_type: MemoryScopeType | str,
    summary: str,
    content: str,
    source_type: str,
    project_id: str | None = None,
    topic: str | None = None,
    source_reference: str | None = None,
    confidence: float = 1.0,
    sensitivity: MemorySensitivity | str = "standard",
    confirmation_status:
        MemoryConfirmationStatus | str = "not_required",
    expires_at: datetime | None = None,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    now = datetime.now(timezone.utc)

    normalized_memory_type = _normalize_choice(
        memory_type,
        field_name="memory_type",
        allowed_values=MEMORY_TYPES,
    )

    normalized_scope_type = _normalize_choice(
        scope_type,
        field_name="scope_type",
        allowed_values=MEMORY_SCOPE_TYPES,
    )

    normalized_summary = _normalize_required_text(
        summary,
        field_name="summary",
        maximum_length=MAX_MEMORY_SUMMARY_LENGTH,
    )

    normalized_content = _normalize_required_text(
        content,
        field_name="content",
        maximum_length=MAX_MEMORY_CONTENT_LENGTH,
    )

    normalized_source_type = (
        _normalize_required_text(
            source_type,
            field_name="source_type",
            maximum_length=(
                MAX_MEMORY_SOURCE_TYPE_LENGTH
            ),
        )
    )

    normalized_project_id = (
        _normalize_optional_text(
            project_id,
            field_name="project_id",
            maximum_length=(
                MAX_MEMORY_PROJECT_ID_LENGTH
            ),
        )
    )

    normalized_topic = _normalize_optional_text(
        topic,
        field_name="topic",
        maximum_length=MAX_MEMORY_TOPIC_LENGTH,
    )

    normalized_source_reference = (
        _normalize_optional_text(
            source_reference,
            field_name="source_reference",
            maximum_length=(
                MAX_MEMORY_SOURCE_REFERENCE_LENGTH
            ),
        )
    )

    normalized_confidence = _normalize_confidence(
        confidence
    )

    normalized_sensitivity = _normalize_choice(
        sensitivity,
        field_name="sensitivity",
        allowed_values=MEMORY_SENSITIVITIES,
    )

    normalized_confirmation_status = (
        _normalize_choice(
            confirmation_status,
            field_name="confirmation_status",
            allowed_values=(
                MEMORY_CONFIRMATION_STATUSES
            ),
        )
    )

    normalized_created_by = _normalize_choice(
        created_by,
        field_name="created_by",
        allowed_values=MEMORY_CREATED_BY_VALUES,
    )

    normalized_expiration = (
        _normalize_expiration(
            expires_at,
            now=now,
        )
    )

    if (
        normalized_scope_type == "project"
        and normalized_project_id is None
    ):
        raise ValueError(
            "Una memoria de proyecto requiere "
            "project_id."
        )

    if (
        normalized_scope_type != "project"
        and normalized_project_id is not None
    ):
        raise ValueError(
            "project_id solo puede utilizarse con "
            "una memoria de ámbito project."
        )

    if (
        normalized_sensitivity == "sensitive"
        and normalized_confirmation_status
        != "confirmed"
    ):
        raise ValueError(
            "Una memoria sensible requiere "
            "confirmación explícita."
        )

    memory_id = str(uuid4())
    timestamp = now.isoformat()

    with database.database_connection() as connection:
        if normalized_project_id is not None:
            project_row = connection.execute(
                """
                SELECT project_id
                FROM projects
                WHERE project_id = ?
                  AND is_active = 1
                """,
                (normalized_project_id,),
            ).fetchone()

            if project_row is None:
                raise ValueError(
                    "El proyecto indicado no existe "
                    "o no está activo."
                )

        connection.execute(
            """
            INSERT INTO memories (
                memory_id,
                memory_type,
                scope_type,
                project_id,
                topic,
                source_type,
                source_reference,
                confidence,
                sensitivity,
                confirmation_status,
                expires_at,
                is_active,
                deactivated_at,
                current_version,
                created_at,
                updated_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                1, NULL, 1, ?, ?
            )
            """,
            (
                memory_id,
                normalized_memory_type,
                normalized_scope_type,
                normalized_project_id,
                normalized_topic,
                normalized_source_type,
                normalized_source_reference,
                normalized_confidence,
                normalized_sensitivity,
                normalized_confirmation_status,
                normalized_expiration,
                timestamp,
                timestamp,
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
            VALUES (?, 1, ?, ?, 'created', NULL, ?, ?)
            """,
            (
                memory_id,
                normalized_summary,
                normalized_content,
                normalized_created_by,
                timestamp,
            ),
        )

        row = connection.execute(
            f"""
            {_MEMORY_SELECT_SQL}
            WHERE m.memory_id = ?
            """,
            (memory_id,),
        ).fetchone()

    if row is None:
        raise RuntimeError(
            "La memoria fue guardada pero no pudo "
            "recuperarse."
        )

    return _memory_row_to_record(row)


def get_memory_record(
    memory_id: str,
    *,
    active_only: bool = True,
    include_expired: bool = False,
) -> MemoryRecord | None:
    normalized_memory_id = (
        _normalize_optional_text(
            memory_id,
            field_name="memory_id",
            maximum_length=128,
        )
    )

    if normalized_memory_id is None:
        return None

    normalized_active_only = _validate_boolean(
        active_only,
        field_name="active_only",
    )

    normalized_include_expired = (
        _validate_boolean(
            include_expired,
            field_name="include_expired",
        )
    )

    clauses = ["m.memory_id = ?"]
    parameters: list[object] = [
        normalized_memory_id
    ]

    if normalized_active_only:
        clauses.append("m.is_active = 1")

    if not normalized_include_expired:
        clauses.append(
            """
            (
                m.expires_at IS NULL
                OR m.expires_at > ?
            )
            """
        )
        parameters.append(
            datetime.now(timezone.utc).isoformat()
        )

    where_clause = " AND ".join(clauses)

    with database.database_connection() as connection:
        row = connection.execute(
            f"""
            {_MEMORY_SELECT_SQL}
            WHERE {where_clause}
            """,
            parameters,
        ).fetchone()

    if row is None:
        return None

    return _memory_row_to_record(row)


def list_memory_records(
    *,
    memory_type: MemoryType | str | None = None,
    scope_type: MemoryScopeType | str | None = None,
    project_id: str | None = None,
    topic: str | None = None,
    sensitivity: MemorySensitivity | str | None = None,
    active_only: bool = True,
    include_expired: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[MemoryRecord]:
    normalized_active_only = _validate_boolean(
        active_only,
        field_name="active_only",
    )

    normalized_include_expired = (
        _validate_boolean(
            include_expired,
            field_name="include_expired",
        )
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_MEMORY_LIST_LIMIT
    ):
        raise ValueError(
            "limit debe ser un entero entre 1 y 100."
        )

    if (
        isinstance(offset, bool)
        or not isinstance(offset, int)
        or offset < 0
    ):
        raise ValueError(
            "offset debe ser un entero mayor "
            "o igual a 0."
        )

    normalized_offset = offset

    normalized_memory_type = None

    if memory_type is not None:
        normalized_memory_type = _normalize_choice(
            memory_type,
            field_name="memory_type",
            allowed_values=MEMORY_TYPES,
        )

    normalized_scope_type = None

    if scope_type is not None:
        normalized_scope_type = _normalize_choice(
            scope_type,
            field_name="scope_type",
            allowed_values=MEMORY_SCOPE_TYPES,
        )

    normalized_project_id = None

    if project_id is not None:
        normalized_project_id = (
            _normalize_required_text(
                project_id,
                field_name="project_id",
                maximum_length=(
                    MAX_MEMORY_PROJECT_ID_LENGTH
                ),
            )
        )

    normalized_topic = None

    if topic is not None:
        normalized_topic = _normalize_required_text(
            topic,
            field_name="topic",
            maximum_length=MAX_MEMORY_TOPIC_LENGTH,
        )

    normalized_sensitivity = None

    if sensitivity is not None:
        normalized_sensitivity = (
            _normalize_choice(
                sensitivity,
                field_name="sensitivity",
                allowed_values=(
                    MEMORY_SENSITIVITIES
                ),
            )
        )

    if (
        normalized_project_id is not None
        and normalized_scope_type is not None
        and normalized_scope_type != "project"
    ):
        raise ValueError(
            "project_id no puede combinarse con "
            "un scope_type distinto de project."
        )

    clauses: list[str] = []
    parameters: list[object] = []

    if normalized_memory_type is not None:
        clauses.append("m.memory_type = ?")
        parameters.append(normalized_memory_type)

    if normalized_scope_type is not None:
        clauses.append("m.scope_type = ?")
        parameters.append(normalized_scope_type)

    if normalized_project_id is not None:
        clauses.append("m.scope_type = 'project'")
        clauses.append("m.project_id = ?")
        parameters.append(normalized_project_id)

    if normalized_topic is not None:
        clauses.append(
            "m.topic = ? COLLATE NOCASE"
        )
        parameters.append(normalized_topic)

    if normalized_sensitivity is not None:
        clauses.append("m.sensitivity = ?")
        parameters.append(normalized_sensitivity)

    if normalized_active_only:
        clauses.append("m.is_active = 1")

    if not normalized_include_expired:
        clauses.append(
            """
            (
                m.expires_at IS NULL
                OR m.expires_at > ?
            )
            """
        )
        parameters.append(
            datetime.now(timezone.utc).isoformat()
        )

    where_clause = ""

    if clauses:
        where_clause = (
            "WHERE " + " AND ".join(clauses)
        )

    parameters.extend(
        (
            limit,
            normalized_offset,
        )
    )

    with database.database_connection() as connection:
        rows = connection.execute(
            f"""
            {_MEMORY_SELECT_SQL}
            {where_clause}
            ORDER BY
                m.updated_at DESC,
                m.created_at DESC,
                m.memory_id ASC
            LIMIT ?
            OFFSET ?
            """,
            parameters,
        ).fetchall()

    return [
        _memory_row_to_record(row)
        for row in rows
    ]