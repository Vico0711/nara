import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone

from app.config import AUTHORIZED_APPLICATIONS
from app.tools import application_status
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "applications.inspect_status"


def configured_process_counts() -> Counter[str]:
    return Counter(
        {
            "code.exe": 2,
            "explorer.exe": 1,
            "notepad.exe": 1,
            "opera.exe": 4,
        }
    )


def configure_process_snapshot(
    monkeypatch,
    *,
    counts: Counter[str] | None = None,
    access_denied_count: int = 2,
) -> None:
    monkeypatch.setattr(
        application_status,
        "_scan_process_names",
        lambda: (
            counts or configured_process_counts(),
            access_denied_count,
        ),
    )


def build_valid_output() -> dict:
    rows = application_status._build_application_rows(
        configured_process_counts()
    )

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "applications": rows,
        "access_denied_count": 2,
    }


def test_application_status_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is application_status.execute_application_status
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is application_status.verify_application_status
    )


def test_authorized_catalog_is_unique() -> None:
    application_ids = [
        application.application_id
        for application in AUTHORIZED_APPLICATIONS
    ]
    process_names = [
        process_name.casefold()
        for application in AUTHORIZED_APPLICATIONS
        for process_name in application.process_names
    ]

    assert len(application_ids) == 6
    assert len(application_ids) == len(
        set(application_ids)
    )
    assert len(process_names) == len(
        set(process_names)
    )


def test_collects_only_authorized_applications(
    monkeypatch,
) -> None:
    configure_process_snapshot(monkeypatch)

    result = (
        application_status._collect_application_status()
    )
    applications = {
        row["application_id"]: row
        for row in result["applications"]
    }

    assert len(applications) == 6
    assert applications["visual_studio_code"][
        "process_count"
    ] == 2
    assert applications["visual_studio_code"][
        "running"
    ] is True
    assert applications["opera_browser"][
        "process_count"
    ] == 4
    assert applications["calculator"]["running"] is False
    assert applications["windows_terminal"][
        "running"
    ] is False
    assert result["access_denied_count"] == 2


def test_verifier_accepts_consistent_status(
    monkeypatch,
) -> None:
    configure_process_snapshot(monkeypatch)

    verification = asyncio.run(
        application_status.verify_application_status(
            {},
            build_valid_output(),
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_changed_process_count(
    monkeypatch,
) -> None:
    configure_process_snapshot(
        monkeypatch,
        counts=Counter(
            {
                "code.exe": 1,
                "explorer.exe": 1,
                "notepad.exe": 1,
                "opera.exe": 4,
            }
        ),
    )
    output = build_valid_output()

    verification = asyncio.run(
        application_status.verify_application_status(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La cantidad de procesos cambió o no "
        "coincide con la verificación."
        in verification.evidence["issues"]
    )


def test_verifier_rejects_stale_or_unknown_data(
    monkeypatch,
) -> None:
    configure_process_snapshot(monkeypatch)
    output = build_valid_output()

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()
    output["applications"][0][
        "application_id"
    ] = "unauthorized_application"

    verification = asyncio.run(
        application_status.verify_application_status(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La consulta no corresponde a una captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "El resultado contiene una aplicación no autorizada."
        in verification.evidence["issues"]
    )