import json
import os
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4
from .memory.schema import (
    initialize_memory_schema,
)

SCHEMA_VERSION = 5
DATABASE_FILENAME = "nara.db"
PERSISTENT_PERMISSION_POLICIES = frozenset(
    {
        "deny",
        "ask",
        "allow_always",
    }
)
MAX_PROJECT_NAME_LENGTH = 80
MAX_PROJECT_DESCRIPTION_LENGTH = 500
MAX_PROJECT_ROOT_ID_LENGTH = 40
MAX_PROJECT_RELATIVE_PATH_LENGTH = 512
MAX_NOTE_TITLE_LENGTH = 120
MAX_NOTE_CONTENT_LENGTH = 4000
MAX_NOTE_LIST_LIMIT = 100

def resolve_data_directory() -> Path:
    custom_directory = os.getenv("NARA_DATA_DIR")

    if custom_directory:
        return Path(custom_directory).expanduser()

    if os.name == "nt":
        local_app_data = os.getenv("LOCALAPPDATA")

        if local_app_data:
            return Path(local_app_data) / "NARA"

    return Path.home() / ".local" / "state" / "NARA"


DATA_DIRECTORY = resolve_data_directory()
DATABASE_PATH = DATA_DIRECTORY / DATABASE_FILENAME


@contextmanager
def database_connection() -> Iterator[sqlite3.Connection]:
    DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=5,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with database_connection() as connection:
        connection.execute("PRAGMA journal_mode = WAL")

        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                outcome TEXT NOT NULL
                    CHECK (outcome IN ('success', 'failure', 'cancelled')),
                source TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_audit_events_created_at
                ON audit_events(created_at);

            CREATE TABLE IF NOT EXISTS permission_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                capability TEXT NOT NULL,
                action TEXT NOT NULL,
                policy TEXT NOT NULL
                    CHECK (
                        policy IN (
                            'deny',
                            'ask',
                            'allow_session',
                            'allow_always'
                        )
                    ),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(capability, action)
            );

            CREATE TABLE IF NOT EXISTS projects (
                project_id TEXT PRIMARY KEY,
                name TEXT NOT NULL
                    CHECK (
                        length(trim(name))
                        BETWEEN 1 AND 80
                    ),
                root_id TEXT NOT NULL,
                relative_path TEXT NOT NULL,
                description TEXT
                    CHECK (
                        description IS NULL
                        OR length(description) <= 500
                    ),
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(root_id, relative_path)
            );

            CREATE INDEX IF NOT EXISTS idx_projects_active_name
                ON projects(
                    is_active,
                    name COLLATE NOCASE
                );

            CREATE TABLE IF NOT EXISTS notes (
                note_id TEXT PRIMARY KEY,
                title TEXT NOT NULL
                    CHECK (
                        length(trim(title))
                        BETWEEN 1 AND 120
                    ),
                content TEXT NOT NULL
                    CHECK (
                        length(trim(content))
                        BETWEEN 1 AND 4000
                    ),
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_notes_active_updated_at
                ON notes(
                    is_active,
                    updated_at DESC,
                    note_id ASC
                );

            """
        )

        initialize_memory_schema(connection)

        connection.execute(
            """
            INSERT INTO schema_metadata (key, value)
            VALUES ('schema_version', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (str(SCHEMA_VERSION),),
        )


def record_audit_event(
    event_type: str,
    outcome: str,
    source: str,
    details: Mapping[str, Any] | None = None,
) -> None:
    created_at = datetime.now(timezone.utc).isoformat()
    details_json = (
        json.dumps(
            dict(details),
            ensure_ascii=False,
            sort_keys=True,
        )
        if details
        else None
    )

    with database_connection() as connection:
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
                created_at,
            ),
        )

def get_recent_audit_failures(
    since: datetime,
    *,
    limit: int = 20,
) -> tuple[int, list[dict[str, Any]]]:
    if since.tzinfo is None or since.utcoffset() is None:
        raise ValueError(
            "La fecha inicial debe incluir zona horaria."
        )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 100
    ):
        raise ValueError(
            "El límite debe ser un entero entre 1 y 100."
        )

    normalized_since = (
        since.astimezone(timezone.utc).isoformat()
    )

    with database_connection() as connection:
        total_row = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM audit_events
            WHERE outcome = 'failure'
              AND created_at >= ?
            """,
            (normalized_since,),
        ).fetchone()

        rows = connection.execute(
            """
            SELECT
                id,
                event_type,
                outcome,
                source,
                details_json,
                created_at
            FROM audit_events
            WHERE outcome = 'failure'
              AND created_at >= ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (
                normalized_since,
                limit,
            ),
        ).fetchall()

    total = (
        int(total_row["total"])
        if total_row is not None
        else 0
    )

    events: list[dict[str, Any]] = []

    for row in rows:
        details: dict[str, Any] = {}
        raw_details = row["details_json"]

        if raw_details:
            try:
                decoded_details = json.loads(raw_details)
            except (json.JSONDecodeError, TypeError):
                decoded_details = {}

            if isinstance(decoded_details, dict):
                details = decoded_details

        events.append(
            {
                "id": int(row["id"]),
                "event_type": str(row["event_type"]),
                "outcome": str(row["outcome"]),
                "source": str(row["source"]),
                "details": details,
                "created_at": str(row["created_at"]),
            }
        )

    return total, events

def get_database_status() -> tuple[int, int]:
    with database_connection() as connection:
        version_row = connection.execute(
            """
            SELECT value
            FROM schema_metadata
            WHERE key = 'schema_version'
            """
        ).fetchone()

        audit_row = connection.execute(
            "SELECT COUNT(*) AS total FROM audit_events"
        ).fetchone()

    schema_version = (
        int(version_row["value"])
        if version_row is not None
        else 0
    )
    audit_event_count = (
        int(audit_row["total"])
        if audit_row is not None
        else 0
    )

    return schema_version, audit_event_count

def get_permission_policy(
    capability: str,
    action: str,
) -> str | None:
    with database_connection() as connection:
        row = connection.execute(
            """
            SELECT policy
            FROM permission_rules
            WHERE capability = ? AND action = ?
            """,
            (capability, action),
        ).fetchone()

    return str(row["policy"]) if row is not None else None


def set_permission_policy(
    capability: str,
    action: str,
    policy: str,
) -> None:
    if policy not in PERSISTENT_PERMISSION_POLICIES:
        raise ValueError(
            "Solo deny, ask y allow_always pueden guardarse "
            "de forma persistente."
        )

    now = datetime.now(timezone.utc).isoformat()

    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO permission_rules (
                capability,
                action,
                policy,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(capability, action) DO UPDATE SET
                policy = excluded.policy,
                updated_at = excluded.updated_at
            """,
            (
                capability,
                action,
                policy,
                now,
                now,
            ),
        )


def delete_permission_rule(
    capability: str,
    action: str,
) -> bool:
    with database_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM permission_rules
            WHERE capability = ? AND action = ?
            """,
            (capability, action),
        )

    return cursor.rowcount > 0

def _project_row_to_dict(
    row: sqlite3.Row,
) -> dict[str, Any]:
    return {
        "project_id": str(row["project_id"]),
        "name": str(row["name"]),
        "root_id": str(row["root_id"]),
        "relative_path": str(row["relative_path"]),
        "description": (
            str(row["description"])
            if row["description"] is not None
            else None
        ),
        "is_active": bool(row["is_active"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def create_project_record(
    *,
    name: str,
    root_id: str,
    relative_path: str,
    description: str | None = None,
) -> dict[str, Any]:
    normalized_name = name.strip()
    normalized_root_id = root_id.strip()
    normalized_relative_path = (
        relative_path.strip()
    )
    normalized_description = (
        description.strip()
        if description is not None
        else None
    )

    if not (
        1
        <= len(normalized_name)
        <= MAX_PROJECT_NAME_LENGTH
    ):
        raise ValueError(
            "El nombre del proyecto debe tener "
            "entre 1 y 80 caracteres."
        )

    if not (
        1
        <= len(normalized_root_id)
        <= MAX_PROJECT_ROOT_ID_LENGTH
    ):
        raise ValueError(
            "El identificador de raíz del proyecto "
            "no es válido."
        )

    if not (
        1
        <= len(normalized_relative_path)
        <= MAX_PROJECT_RELATIVE_PATH_LENGTH
    ):
        raise ValueError(
            "La ruta relativa del proyecto "
            "no es válida."
        )

    if normalized_description == "":
        normalized_description = None

    if (
        normalized_description is not None
        and len(normalized_description)
        > MAX_PROJECT_DESCRIPTION_LENGTH
    ):
        raise ValueError(
            "La descripción del proyecto supera "
            "los 500 caracteres."
        )

    project_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()

    try:
        with database_connection() as connection:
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
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    project_id,
                    normalized_name,
                    normalized_root_id,
                    normalized_relative_path,
                    normalized_description,
                    now,
                    now,
                ),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(
            "Ya existe un proyecto registrado "
            "para esa ruta."
        ) from error

    project = get_project_record(project_id)

    if project is None:
        raise RuntimeError(
            "El proyecto fue guardado pero no pudo "
            "recuperarse."
        )

    return project


def get_project_record(
    project_id: str,
) -> dict[str, Any] | None:
    normalized_project_id = project_id.strip()

    if not normalized_project_id:
        return None

    with database_connection() as connection:
        row = connection.execute(
            """
            SELECT
                project_id,
                name,
                root_id,
                relative_path,
                description,
                is_active,
                created_at,
                updated_at
            FROM projects
            WHERE project_id = ?
            """,
            (normalized_project_id,),
        ).fetchone()

    if row is None:
        return None

    return _project_row_to_dict(row)


def list_project_records(
    *,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    if not isinstance(active_only, bool):
        raise ValueError(
            "active_only debe ser un valor booleano."
        )

    where_clause = (
        "WHERE is_active = 1"
        if active_only
        else ""
    )

    with database_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT
                project_id,
                name,
                root_id,
                relative_path,
                description,
                is_active,
                created_at,
                updated_at
            FROM projects
            {where_clause}
            ORDER BY
                name COLLATE NOCASE ASC,
                created_at ASC,
                project_id ASC
            """
        ).fetchall()

    return [
        _project_row_to_dict(row)
        for row in rows
    ]

def _note_row_to_dict(
    row: sqlite3.Row,
) -> dict[str, Any]:
    return {
        "note_id": str(row["note_id"]),
        "title": str(row["title"]),
        "content": str(row["content"]),
        "is_active": bool(row["is_active"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def create_note_record(
    *,
    title: str,
    content: str,
) -> dict[str, Any]:
    normalized_title = title.strip()
    normalized_content = content.strip()

    if not (
        1
        <= len(normalized_title)
        <= MAX_NOTE_TITLE_LENGTH
    ):
        raise ValueError(
            "El título de la nota debe tener "
            "entre 1 y 120 caracteres."
        )

    if not (
        1
        <= len(normalized_content)
        <= MAX_NOTE_CONTENT_LENGTH
    ):
        raise ValueError(
            "El contenido de la nota debe tener "
            "entre 1 y 4000 caracteres."
        )

    note_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()

    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO notes (
                note_id,
                title,
                content,
                is_active,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (
                note_id,
                normalized_title,
                normalized_content,
                now,
                now,
            ),
        )

    note = get_note_record(note_id)

    if note is None:
        raise RuntimeError(
            "La nota fue guardada pero no pudo recuperarse."
        )

    return note


def get_note_record(
    note_id: str,
    *,
    active_only: bool = True,
) -> dict[str, Any] | None:
    if not isinstance(active_only, bool):
        raise ValueError(
            "active_only debe ser un valor booleano."
        )

    normalized_note_id = note_id.strip()

    if not normalized_note_id:
        return None

    active_clause = (
        "AND is_active = 1"
        if active_only
        else ""
    )

    with database_connection() as connection:
        row = connection.execute(
            f"""
            SELECT
                note_id,
                title,
                content,
                is_active,
                created_at,
                updated_at
            FROM notes
            WHERE note_id = ?
            {active_clause}
            """,
            (normalized_note_id,),
        ).fetchone()

    if row is None:
        return None

    return _note_row_to_dict(row)


def list_note_records(
    *,
    active_only: bool = True,
    limit: int = 50,
) -> list[dict[str, Any]]:
    if not isinstance(active_only, bool):
        raise ValueError(
            "active_only debe ser un valor booleano."
        )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_NOTE_LIST_LIMIT
    ):
        raise ValueError(
            "El límite debe ser un entero entre 1 y 100."
        )

    where_clause = (
        "WHERE is_active = 1"
        if active_only
        else ""
    )

    with database_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT
                note_id,
                title,
                content,
                is_active,
                created_at,
                updated_at
            FROM notes
            {where_clause}
            ORDER BY
                updated_at DESC,
                created_at DESC,
                note_id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        _note_row_to_dict(row)
        for row in rows
    ]