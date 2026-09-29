import asyncio
import pytest

from app.confirmations import ToolConfirmationStore
from datetime import datetime, timedelta, timezone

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
    ToolConfirmationNotFoundError,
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
    confirmation_store: ToolConfirmationStore | None = None,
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
        confirmation_store=confirmation_store,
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

def test_reports_active_execution_and_returns_to_idle() -> None:
    async def scenario() -> None:
        executor_started = asyncio.Event()
        allow_completion = asyncio.Event()

        async def waiting_executor(
            _arguments: dict,
        ) -> dict:
            executor_started.set()
            await allow_completion.wait()

            return {"ok": True}

        runtime = build_runtime(
            contract=build_contract(),
            executor=waiting_executor,
            verifier=successful_verifier,
        )

        task = asyncio.create_task(
            runtime.run(build_proposal())
        )

        await executor_started.wait()

        active = runtime.get_activity_snapshot()

        assert active.active_run_count == 1
        assert active.pending_confirmation_count == 0
        assert active.is_idle is False

        allow_completion.set()

        result = await task
        idle = runtime.get_activity_snapshot()

        assert result.status == ToolRunStatus.SUCCESS
        assert idle.active_run_count == 0
        assert idle.pending_confirmation_count == 0
        assert idle.is_idle is True

    asyncio.run(scenario())

def test_audits_successful_verified_result() -> None:
    events = []

    def audit_writer(
        event_type,
        outcome,
        source,
        details,
    ) -> None:
        events.append(
            {
                "event_type": event_type,
                "outcome": outcome,
                "source": source,
                "details": dict(details or {}),
            }
        )

    runtime = build_runtime(
        contract=build_contract(),
        executor=successful_executor,
        verifier=successful_verifier,
        audit_writer=audit_writer,
    )

    result = run(runtime)

    assert result.status == ToolRunStatus.SUCCESS
    assert len(events) == 1
    assert events[0]["event_type"] == (
        "tool.runtime_completed"
    )
    assert events[0]["outcome"] == "success"
    assert events[0]["source"] == "tool_runtime"
    assert events[0]["details"]["tool_name"] == (
        TOOL_NAME
    )
    assert events[0]["details"]["status"] == "success"
    assert events[0]["details"]["verified"] is True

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
    activity = runtime.get_activity_snapshot()

    assert result.status == ToolRunStatus.CONFIRMATION_REQUIRED
    assert activity.active_run_count == 0
    assert activity.pending_confirmation_count == 1
    assert activity.is_idle is False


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

def test_approved_confirmation_executes_once() -> None:
    execution_count = 0

    async def counting_executor(
        _arguments: dict,
    ) -> dict:
        nonlocal execution_count
        execution_count += 1

        return {"ok": True}

    runtime = build_runtime(
        contract=build_contract(
            confirmation_mode=ConfirmationMode.ALWAYS
        ),
        executor=counting_executor,
        verifier=successful_verifier,
    )

    pending_result = run(runtime)

    assert (
        pending_result.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )
    assert pending_result.confirmation_expires_at is not None
    assert execution_count == 0

    approved_result = asyncio.run(
        runtime.resolve_confirmation(
            pending_result.request_id,
            approved=True,
        )
    )

    assert approved_result.status == ToolRunStatus.SUCCESS
    assert approved_result.data == {"ok": True}
    assert execution_count == 1

    with pytest.raises(
        ToolConfirmationNotFoundError
    ):
        asyncio.run(
            runtime.resolve_confirmation(
                pending_result.request_id,
                approved=True,
            )
        )

    assert execution_count == 1


def test_rejected_confirmation_does_not_execute() -> None:
    execution_count = 0

    async def counting_executor(
        _arguments: dict,
    ) -> dict:
        nonlocal execution_count
        execution_count += 1

        return {"ok": True}

    runtime = build_runtime(
        contract=build_contract(
            confirmation_mode=ConfirmationMode.ALWAYS
        ),
        executor=counting_executor,
        verifier=successful_verifier,
    )

    pending_result = run(runtime)

    rejected_result = asyncio.run(
        runtime.resolve_confirmation(
            pending_result.request_id,
            approved=False,
        )
    )

    assert rejected_result.status == ToolRunStatus.CANCELLED
    assert execution_count == 0


def test_expired_confirmation_does_not_execute() -> None:
    current_time = [
        datetime.now(timezone.utc)
    ]
    store = ToolConfirmationStore(
        ttl_seconds=120,
        clock=lambda: current_time[0],
    )
    execution_count = 0

    async def counting_executor(
        _arguments: dict,
    ) -> dict:
        nonlocal execution_count
        execution_count += 1

        return {"ok": True}

    runtime = build_runtime(
        contract=build_contract(
            confirmation_mode=ConfirmationMode.ALWAYS
        ),
        executor=counting_executor,
        verifier=successful_verifier,
        confirmation_store=store,
    )

    pending_result = run(runtime)

    current_time[0] += timedelta(seconds=121)

    with pytest.raises(
        ToolConfirmationNotFoundError
    ):
        asyncio.run(
            runtime.resolve_confirmation(
                pending_result.request_id,
                approved=True,
            )
        )

    assert execution_count == 0