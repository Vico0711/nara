import asyncio
from datetime import datetime, timezone

from app.permissions import PermissionEngine
from app.supervisor import ToolSupervisor
from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolCallProposal,
    ToolContract,
    ToolRiskLevel,
)
from app.tools.registry import ToolRegistry
from app.tools.runtime import (
    ToolExecutorRegistry,
    ToolRunStatus,
    ToolRuntime,
    ToolVerifierRegistry,
    VerificationResult,
)


TOOL_NAME = "system.simulated_check"


def build_contract(
    *,
    confirmation_mode: ConfirmationMode = ConfirmationMode.NEVER,
) -> ToolContract:
    return ToolContract(
        name=TOOL_NAME,
        display_name="Comprobación simulada",
        description="Herramienta utilizada en una simulación segura.",
        version="0.1.0",
        capability="system",
        action="simulated_check",
        risk_level=ToolRiskLevel.READ_ONLY,
        confirmation_mode=confirmation_mode,
        availability=ToolAvailability.AVAILABLE,
        timeout_seconds=5,
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "ok": {"type": "boolean"},
            },
            "required": ["ok"],
            "additionalProperties": False,
        },
    )


def build_proposal(
    tool_name: str = TOOL_NAME,
) -> ToolCallProposal:
    return ToolCallProposal(
        tool_name=tool_name,
        arguments={},
        requested_by="user",
        created_at=datetime.now(timezone.utc),
    )


def build_runtime(
    *,
    contract: ToolContract | None = None,
    executor=None,
    verifier=None,
    audit_writer=None,
) -> ToolRuntime:
    registry = ToolRegistry()

    if contract is not None:
        registry.register(contract)

    permissions = PermissionEngine(
        policy_reader=lambda _capability, _action: None,
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )

    supervisor = ToolSupervisor(
        registry=registry,
        permission_engine=permissions,
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )

    executors = ToolExecutorRegistry()
    verifiers = ToolVerifierRegistry()

    if executor is not None:
        executors.register(TOOL_NAME, executor)

    if verifier is not None:
        verifiers.register(TOOL_NAME, verifier)

    return ToolRuntime(
        registry=registry,
        supervisor=supervisor,
        executors=executors,
        verifiers=verifiers,
        audit_writer=(
            audit_writer
            or (
                lambda _type, _outcome, _source, _details: None
            )
        ),
    )


async def successful_executor(_arguments: dict) -> dict:
    return {"ok": True}


async def successful_verifier(
    _arguments: dict,
    output: dict,
) -> VerificationResult:
    return VerificationResult(
        passed=output["ok"] is True,
        summary="El resultado simulado coincide con la evidencia.",
        evidence={"observed_ok": output["ok"]},
    )


def run(runtime: ToolRuntime, proposal=None):
    return asyncio.run(
        runtime.run(proposal or build_proposal())
    )


def test_completes_verified_vertical_flow() -> None:
    runtime = build_runtime(
        contract=build_contract(),
        executor=successful_executor,
        verifier=successful_verifier,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.SUCCESS
    assert result.data == {"ok": True}
    assert result.verification is not None
    assert result.verification.passed


def test_rejects_unknown_tool() -> None:
    runtime = build_runtime()

    result = run(
        runtime,
        build_proposal("system.unknown"),
    )

    assert result.status == ToolRunStatus.REJECTED


def test_stops_when_confirmation_is_required() -> None:
    runtime = build_runtime(
        contract=build_contract(
            confirmation_mode=ConfirmationMode.IF_NOT_ALLOWED
        ),
        executor=successful_executor,
        verifier=successful_verifier,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.CONFIRMATION_REQUIRED


def test_fails_without_executor() -> None:
    runtime = build_runtime(
        contract=build_contract(),
        verifier=successful_verifier,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.FAILURE


def test_fails_without_verifier() -> None:
    runtime = build_runtime(
        contract=build_contract(),
        executor=successful_executor,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.FAILURE


def test_rejects_invalid_output() -> None:
    async def invalid_executor(_arguments: dict) -> dict:
        return {"unexpected": True}

    runtime = build_runtime(
        contract=build_contract(),
        executor=invalid_executor,
        verifier=successful_verifier,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.FAILURE
    assert result.data is None


def test_rejects_failed_verification() -> None:
    async def failed_verifier(
        _arguments: dict,
        _output: dict,
    ) -> VerificationResult:
        return VerificationResult(
            passed=False,
            summary="La evidencia no confirmó el resultado.",
        )

    runtime = build_runtime(
        contract=build_contract(),
        executor=successful_executor,
        verifier=failed_verifier,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.FAILURE
    assert result.data is None


def test_audit_failure_invalidates_result() -> None:
    def failing_audit(
        _type: str,
        _outcome: str,
        _source: str,
        _details: object,
    ) -> None:
        raise RuntimeError("Audit unavailable")

    runtime = build_runtime(
        contract=build_contract(),
        executor=successful_executor,
        verifier=successful_verifier,
        audit_writer=failing_audit,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.FAILURE
    assert result.data is None