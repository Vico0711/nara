import asyncio
from datetime import datetime, timedelta, timezone

from app.tools import system_recent_errors

from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)

TOOL_NAME = "system.inspect_recent_errors"

def build_raw_failures(
    captured_at: datetime,
) -> list[dict]:
    return [
        {
            "id": 12,
            "event_type": "watchdog.core_unavailable",
            "outcome": "failure",
            "source": "nara-watchdog",
            "details": {
                "current_state": "offline",
                "probe_detail": "connection_failed",
                "private_value": "no debe exponerse",
            },
            "created_at": (
                captured_at - timedelta(minutes=2)
            ).isoformat(),
        },
        {
            "id": 11,
            "event_type": "tool.runtime_completed",
            "outcome": "failure",
            "source": "tool_runtime",
            "details": {
                "tool_name": "system.inspect_gpu",
                "status": "failure",
                "request_id": "private-request-id",
            },
            "created_at": (
                captured_at - timedelta(minutes=5)
            ).isoformat(),
        },
    ]


def test_collects_empty_recent_error_state(
    monkeypatch,
) -> None:
    def fake_reader(
        since: datetime,
        *,
        limit: int,
    ):
        assert since.tzinfo is not None
        assert limit == 20
        return 0, []

    monkeypatch.setattr(
        system_recent_errors,
        "get_recent_audit_failures",
        fake_reader,
    )

    result = asyncio.run(
        system_recent_errors.execute_system_recent_errors(
            {}
        )
    )

    assert result["window_hours"] == 24
    assert result["failure_count"] == 0
    assert result["returned_count"] == 0
    assert result["truncated"] is False
    assert result["events"] == []


def test_presents_only_safe_failure_information(
    monkeypatch,
) -> None:
    captured_at = datetime.now(timezone.utc)
    raw_failures = build_raw_failures(captured_at)

    monkeypatch.setattr(
        system_recent_errors,
        "get_recent_audit_failures",
        lambda since, *, limit: (
            2,
            raw_failures,
        ),
    )

    result = asyncio.run(
        system_recent_errors.execute_system_recent_errors(
            {}
        )
    )

    assert result["failure_count"] == 2
    assert result["returned_count"] == 2

    watchdog_event = result["events"][0]

    assert watchdog_event == {
        "audit_event_id": 12,
        "category": "core_unavailable",
        "component": "Supervisor independiente",
        "summary": (
            "El supervisor detectó que el núcleo local "
            "no estaba disponible."
        ),
        "tool_name": None,
        "occurred_at": raw_failures[0]["created_at"],
    }

    tool_event = result["events"][1]

    assert tool_event["category"] == "tool_execution"
    assert tool_event["tool_name"] == (
        "system.inspect_gpu"
    )
    assert "private_value" not in str(result)
    assert "private-request-id" not in str(result)


def test_verifier_accepts_consistent_recent_errors(
    monkeypatch,
) -> None:
    captured_at = datetime.now(timezone.utc)
    raw_failures = build_raw_failures(captured_at)

    monkeypatch.setattr(
        system_recent_errors,
        "get_recent_audit_failures",
        lambda since, *, limit: (
            2,
            raw_failures,
        ),
    )

    output = asyncio.run(
        system_recent_errors.execute_system_recent_errors(
            {}
        )
    )

    verification = asyncio.run(
        system_recent_errors.verify_system_recent_errors(
            {},
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_modified_result(
    monkeypatch,
) -> None:
    captured_at = datetime.now(timezone.utc)
    raw_failures = build_raw_failures(captured_at)

    monkeypatch.setattr(
        system_recent_errors,
        "get_recent_audit_failures",
        lambda since, *, limit: (
            2,
            raw_failures,
        ),
    )

    output = asyncio.run(
        system_recent_errors.execute_system_recent_errors(
            {}
        )
    )

    output["failure_count"] = 3
    output["events"][0]["summary"] = (
        "Contenido modificado"
    )

    verification = asyncio.run(
        system_recent_errors.verify_system_recent_errors(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La cantidad de fallos no coincide con la auditoría."
        in verification.evidence["issues"]
    )
    assert (
        "Los eventos informados no coinciden con la auditoría."
        in verification.evidence["issues"]
    )


def test_rejects_unsafe_tool_name() -> None:
    event = {
        "id": 1,
        "event_type": "tool.runtime_completed",
        "outcome": "failure",
        "source": "tool_runtime",
        "details": {
            "tool_name": "invalid tool name",
        },
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    presented = system_recent_errors._present_failure(
        event
    )

    assert presented["tool_name"] is None
    assert presented["summary"] == (
        "Una herramienta terminó con un fallo."
    )

def test_system_recent_errors_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is system_recent_errors.execute_system_recent_errors
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is system_recent_errors.verify_system_recent_errors
    )