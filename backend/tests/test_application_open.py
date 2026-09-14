import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from app.tools import application_open
from app.tools.builtin import register_builtin_tools
from app.tools.contracts import (
    ConfirmationMode,
    ToolRiskLevel,
)
from app.tools.registry import tool_registry
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "applications.open"


def build_valid_output() -> dict:
    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "application_id": "notepad",
        "display_name": "Bloc de notas",
        "launch_accepted": True,
        "was_running": False,
        "running_after": True,
        "process_count_before": 0,
        "process_count_after": 1,
        "access_denied_count": 0,
    }


def test_application_open_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is application_open.execute_application_open
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is application_open.verify_application_open
    )

    contract = tool_registry.get(TOOL_NAME)

    assert contract is not None
    assert contract.risk_level == ToolRiskLevel.LOW
    assert (
        contract.confirmation_mode
        == ConfirmationMode.ALWAYS
    )


def test_opens_only_configured_launch_target(
    monkeypatch,
) -> None:
    snapshots = iter(
        [
            (Counter(), 0),
            (Counter({"notepad.exe": 1}), 0),
        ]
    )
    launched_targets: list[str] = []

    monkeypatch.setattr(
        application_open,
        "_scan_process_names",
        lambda: next(snapshots),
    )
    monkeypatch.setattr(
        application_open,
        "_launch_target",
        launched_targets.append,
    )

    result = asyncio.run(
        application_open.execute_application_open(
            {"application_id": "notepad"}
        )
    )

    assert launched_targets == ["notepad.exe"]
    assert result["application_id"] == "notepad"
    assert result["launch_accepted"] is True
    assert result["was_running"] is False
    assert result["running_after"] is True
    assert result["process_count_before"] == 0
    assert result["process_count_after"] == 1


def test_rejects_unknown_application() -> None:
    with pytest.raises(
        ValueError,
        match="no está autorizada",
    ):
        asyncio.run(
            application_open.execute_application_open(
                {
                    "application_id": (
                        "unauthorized_application"
                    )
                }
            )
        )


def test_verifier_accepts_running_application(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_open,
        "_scan_process_names",
        lambda: (
            Counter({"notepad.exe": 1}),
            0,
        ),
    )

    verification = asyncio.run(
        application_open.verify_application_open(
            {"application_id": "notepad"},
            build_valid_output(),
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_missing_application(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_open,
        "_scan_process_names",
        lambda: (Counter(), 0),
    )
    output = build_valid_output()
    output["running_after"] = False
    output["process_count_after"] = 0

    verification = asyncio.run(
        application_open.verify_application_open(
            {"application_id": "notepad"},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La aplicación no fue detectada después de "
        "la solicitud de apertura."
        in verification.evidence["issues"]
    )
    assert (
        "La aplicación no permaneció en ejecución "
        "durante la verificación."
        in verification.evidence["issues"]
    )


def test_verifier_rejects_stale_or_different_request(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_open,
        "_scan_process_names",
        lambda: (
            Counter({"notepad.exe": 1}),
            0,
        ),
    )
    output = build_valid_output()
    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()

    stale_verification = asyncio.run(
        application_open.verify_application_open(
            {"application_id": "notepad"},
            output,
        )
    )

    assert stale_verification.passed is False
    assert (
        "La comprobación no corresponde a una "
        "ejecución reciente."
        in stale_verification.evidence["issues"]
    )

    different_verification = asyncio.run(
        application_open.verify_application_open(
            {"application_id": "calculator"},
            output,
        )
    )

    assert different_verification.passed is False
    assert (
        "El resultado no corresponde a la "
        "solicitud confirmada."
        in different_verification.evidence["issues"]
    )