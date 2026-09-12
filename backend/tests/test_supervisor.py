from datetime import datetime, timezone

from app.permissions import PermissionEngine
from app.supervisor import (
    ToolSupervisionStatus,
    ToolSupervisor,
)
from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolCallProposal,
    ToolContract,
    ToolRiskLevel,
)
from app.tools.registry import ToolRegistry


def build_contract(
    *,
    availability: ToolAvailability = ToolAvailability.AVAILABLE,
    confirmation_mode: ConfirmationMode = ConfirmationMode.NEVER,
    input_schema: dict | None = None,
) -> ToolContract:
    return ToolContract(
        name="system.test_supervisor",
        display_name="Probar supervisor",
        description="Herramienta utilizada para probar el supervisor.",
        version="0.1.0",
        capability="system",
        action="test_supervisor",
        risk_level=ToolRiskLevel.READ_ONLY,
        confirmation_mode=confirmation_mode,
        availability=availability,
        timeout_seconds=5,
        input_schema=input_schema or {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    )


def build_proposal(
    tool_name: str = "system.test_supervisor",
    arguments: dict | None = None,
) -> ToolCallProposal:
    return ToolCallProposal(
        tool_name=tool_name,
        arguments=arguments or {},
        requested_by="model",
        created_at=datetime.now(timezone.utc),
    )


def build_supervisor(
    contract: ToolContract | None = None,
) -> ToolSupervisor:
    registry = ToolRegistry()

    if contract is not None:
        registry.register(contract)

    permissions = PermissionEngine(
        policy_reader=lambda _capability, _action: None,
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )

    return ToolSupervisor(
        registry=registry,
        permission_engine=permissions,
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )


def test_rejects_unknown_tool() -> None:
    result = build_supervisor().supervise(
        build_proposal("system.unknown")
    )

    assert result.status == ToolSupervisionStatus.REJECTED


def test_rejects_contract_only_tool() -> None:
    contract = build_contract(
        availability=ToolAvailability.CONTRACT_ONLY
    )

    result = build_supervisor(contract).supervise(
        build_proposal()
    )

    assert result.status == ToolSupervisionStatus.REJECTED


def test_rejects_disabled_tool() -> None:
    contract = build_contract(
        availability=ToolAvailability.DISABLED
    )

    result = build_supervisor(contract).supervise(
        build_proposal()
    )

    assert result.status == ToolSupervisionStatus.REJECTED


def test_rejects_invalid_arguments() -> None:
    contract = build_contract(
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
            "additionalProperties": False,
        }
    )

    result = build_supervisor(contract).supervise(
        build_proposal(arguments={"unexpected": True})
    )

    assert result.status == ToolSupervisionStatus.REJECTED


def test_requests_confirmation_when_required() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.IF_NOT_ALLOWED
    )

    result = build_supervisor(contract).supervise(
        build_proposal()
    )

    assert (
        result.status
        == ToolSupervisionStatus.CONFIRMATION_REQUIRED
    )


def test_marks_valid_proposal_as_ready() -> None:
    result = build_supervisor(
        build_contract()
    ).supervise(build_proposal())

    assert result.status == ToolSupervisionStatus.READY


def test_audit_failure_blocks_ready_proposal() -> None:
    registry = ToolRegistry()
    registry.register(build_contract())

    permissions = PermissionEngine(
        policy_reader=lambda _capability, _action: None,
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )

    def failing_audit(
        _type: str,
        _outcome: str,
        _source: str,
        _details: object,
    ) -> None:
        raise RuntimeError("Audit unavailable")

    supervisor = ToolSupervisor(
        registry=registry,
        permission_engine=permissions,
        audit_writer=failing_audit,
    )

    result = supervisor.supervise(build_proposal())

    assert result.status == ToolSupervisionStatus.REJECTED

def test_confirmed_proposal_is_ready() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.ALWAYS
    )

    result = build_supervisor(contract).supervise(
        build_proposal(),
        confirmed=True,
    )

    assert result.status == ToolSupervisionStatus.READY
    assert result.permission_decision is not None
    assert (
        result.permission_decision.status.value
        == "allowed"
    )