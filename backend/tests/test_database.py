import json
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