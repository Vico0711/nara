import asyncio
from datetime import datetime, timezone

from app.tools import system_diagnostics
from app.tools.runtime import (
    VerificationResult,
    tool_executor_registry,
    tool_verifier_registry,
)
from app.tools.builtin import register_builtin_tools

TOOL_NAME = "system.inspect_diagnostics"

async def successful_executor(
    arguments: dict,
) -> dict:
    assert arguments == {}

    return {"value": 1}


async def successful_verifier(
    arguments: dict,
    output: dict,
) -> VerificationResult:
    assert arguments == {}
    assert output == {"value": 1}

    return VerificationResult(
        passed=True,
        summary="Comprobación verificada.",
        evidence={},
    )


async def failed_verifier(
    arguments: dict,
    output: dict,
) -> VerificationResult:
    return VerificationResult(
        passed=False,
        summary="La comprobación no coincide.",
        evidence={},
    )


async def failing_executor(
    arguments: dict,
) -> dict:
    raise RuntimeError(
        "Este detalle privado no debe exponerse."
    )


def test_defines_all_system_checks() -> None:
    assert [
        name
        for (
            name,
            _,
            _,
        ) in system_diagnostics.CHECK_DEFINITIONS
    ] == [
        "status",
        "resources",
        "gpu",
        "processes",
        "recent_errors",
    ]


def test_run_check_returns_verified_data() -> None:
    result = asyncio.run(
        system_diagnostics._run_check(
            "test",
            successful_executor,
            successful_verifier,
        )
    )

    assert result == {
        "name": "test",
        "status": "success",
        "summary": "Comprobación verificada.",
        "data": {"value": 1},
    }


def test_run_check_hides_execution_exception() -> None:
    result = asyncio.run(
        system_diagnostics._run_check(
            "test",
            failing_executor,
            successful_verifier,
        )
    )

    assert result["status"] == "execution_failed"
    assert result["data"] is None
    assert "detalle privado" not in str(result)


def test_run_check_discards_unverified_data() -> None:
    result = asyncio.run(
        system_diagnostics._run_check(
            "test",
            successful_executor,
            failed_verifier,
        )
    )

    assert result["status"] == "verification_failed"
    assert result["data"] is None
    assert result["summary"] == (
        "La comprobación no coincide."
    )


def test_executes_and_verifies_partial_diagnostics(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        system_diagnostics,
        "CHECK_DEFINITIONS",
        (
            (
                "successful",
                successful_executor,
                successful_verifier,
            ),
            (
                "failed",
                failing_executor,
                successful_verifier,
            ),
        ),
    )

    output = asyncio.run(
        system_diagnostics.execute_system_diagnostics(
            {}
        )
    )

    assert output["complete"] is False
    assert output["check_count"] == 2
    assert output["successful_check_count"] == 1
    assert output["checks"][0]["status"] == "success"
    assert (
        output["checks"][1]["status"]
        == "execution_failed"
    )

    verification = asyncio.run(
        system_diagnostics.verify_system_diagnostics(
            {},
            output,
        )
    )

    assert verification.passed is True
    assert verification.summary == (
        "El autoanálisis parcial fue verificado."
    )
    assert verification.evidence[
        "incomplete_checks"
    ] == ["failed"]

    output["successful_check_count"] = 2

    modified_verification = asyncio.run(
        system_diagnostics.verify_system_diagnostics(
            {},
            output,
        )
    )

    assert modified_verification.passed is False
    assert (
        "La cantidad de comprobaciones exitosas "
        "no coincide."
        in modified_verification.evidence["issues"]
    )

def test_system_diagnostics_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is system_diagnostics.execute_system_diagnostics
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is system_diagnostics.verify_system_diagnostics
    )