import json
import os
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
DATABASE_FILENAME = "nara.db"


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
            """
        )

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