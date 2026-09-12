import pytest

from app import database
from app.permissions import (
    PermissionDecisionStatus,
    PermissionEngine,
    PermissionPolicy,
)
from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolContract,
    ToolRiskLevel,
)


def build_contract(
    *,
    confirmation_mode: ConfirmationMode = ConfirmationMode.NEVER,
    risk_level: ToolRiskLevel = ToolRiskLevel.READ_ONLY,
) -> ToolContract:
    return ToolContract(
        name="system.test_permission",
        display_name="Probar permiso",
        description="Contrato utilizado para probar permisos.",
        version="0.1.0",
        capability="system",
        action="test_permission",
        risk_level=risk_level,
        confirmation_mode=confirmation_mode,
        availability=ToolAvailability.CONTRACT_ONLY,
        timeout_seconds=5,
        input_schema={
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


def create_engine(
    policy: PermissionPolicy | None = None,
) -> PermissionEngine:
    return PermissionEngine(
        policy_reader=lambda _capability, _action: (
            policy.value if policy is not None else None
        ),
        audit_writer=lambda _type, _outcome, _source, _details: None,
    )


def test_read_only_contract_is_allowed_by_default() -> None:
    decision = create_engine().evaluate(build_contract())

    assert decision.status == PermissionDecisionStatus.ALLOWED


def test_unknown_permission_requires_confirmation() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.IF_NOT_ALLOWED,
        risk_level=ToolRiskLevel.LOW,
    )

    decision = create_engine().evaluate(contract)

    assert (
        decision.status
        == PermissionDecisionStatus.CONFIRMATION_REQUIRED
    )


def test_explicit_deny_blocks_tool() -> None:
    decision = create_engine(
        PermissionPolicy.DENY
    ).evaluate(build_contract())

    assert decision.status == PermissionDecisionStatus.DENIED


def test_persistent_permission_allows_tool() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.IF_NOT_ALLOWED,
        risk_level=ToolRiskLevel.LOW,
    )

    decision = create_engine(
        PermissionPolicy.ALLOW_ALWAYS
    ).evaluate(contract)

    assert decision.status == PermissionDecisionStatus.ALLOWED


def test_always_confirmation_cannot_be_bypassed() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.ALWAYS,
        risk_level=ToolRiskLevel.HIGH,
    )

    decision = create_engine(
        PermissionPolicy.ALLOW_ALWAYS
    ).evaluate(contract)

    assert (
        decision.status
        == PermissionDecisionStatus.CONFIRMATION_REQUIRED
    )


def test_session_permission_is_temporary() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.IF_NOT_ALLOWED,
        risk_level=ToolRiskLevel.LOW,
    )
    engine = create_engine()

    engine.allow_for_session(contract)

    assert (
        engine.evaluate(contract).status
        == PermissionDecisionStatus.ALLOWED
    )

    engine.clear_session_permissions()

    assert (
        engine.evaluate(contract).status
        == PermissionDecisionStatus.CONFIRMATION_REQUIRED
    )


def test_audit_failure_blocks_tool() -> None:
    def failing_audit(
        _type: str,
        _outcome: str,
        _source: str,
        _details: object,
    ) -> None:
        raise RuntimeError("Audit unavailable")

    engine = PermissionEngine(
        policy_reader=lambda _capability, _action: None,
        audit_writer=failing_audit,
    )

    decision = engine.evaluate(build_contract())

    assert decision.status == PermissionDecisionStatus.DENIED


def test_persistent_permission_round_trip(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(database, "DATA_DIRECTORY", tmp_path)
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-test.db",
    )

    database.initialize_database()

    assert (
        database.get_permission_policy(
            "system",
            "test_permission",
        )
        is None
    )

    database.set_permission_policy(
        "system",
        "test_permission",
        "allow_always",
    )

    assert (
        database.get_permission_policy(
            "system",
            "test_permission",
        )
        == "allow_always"
    )

    with pytest.raises(ValueError):
        database.set_permission_policy(
            "system",
            "test_permission",
            "allow_session",
        )

def test_explicit_confirmation_allows_always_tool() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.ALWAYS,
        risk_level=ToolRiskLevel.HIGH,
    )

    decision = create_engine().evaluate(
        contract,
        confirmed=True,
    )

    assert decision.status == PermissionDecisionStatus.ALLOWED
    assert "confirmó" in decision.reason


def test_explicit_deny_overrides_confirmation() -> None:
    contract = build_contract(
        confirmation_mode=ConfirmationMode.ALWAYS,
        risk_level=ToolRiskLevel.HIGH,
    )

    decision = create_engine(
        PermissionPolicy.DENY
    ).evaluate(
        contract,
        confirmed=True,
    )

    assert decision.status == PermissionDecisionStatus.DENIED