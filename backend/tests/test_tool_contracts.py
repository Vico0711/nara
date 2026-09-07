import pytest
from pydantic import ValidationError

from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolContract,
    ToolRiskLevel,
)
from app.tools.registry import ToolRegistry


def build_contract(
    name: str,
    *,
    risk_level: ToolRiskLevel = ToolRiskLevel.READ_ONLY,
    confirmation_mode: ConfirmationMode = ConfirmationMode.NEVER,
) -> ToolContract:
    capability, action = name.split(".", maxsplit=1)

    return ToolContract(
        name=name,
        display_name=f"Herramienta {name}",
        description="Contrato utilizado para comprobar las reglas de seguridad.",
        version="0.1.0",
        capability=capability,
        action=action,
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


def test_rejects_high_risk_tool_without_confirmation() -> None:
    with pytest.raises(ValidationError):
        build_contract(
            "system.dangerous_test",
            risk_level=ToolRiskLevel.HIGH,
            confirmation_mode=ConfirmationMode.NEVER,
        )


def test_accepts_high_risk_tool_with_confirmation() -> None:
    contract = build_contract(
        "system.dangerous_test",
        risk_level=ToolRiskLevel.HIGH,
        confirmation_mode=ConfirmationMode.ALWAYS,
    )

    assert contract.confirmation_mode == ConfirmationMode.ALWAYS


def test_registry_rejects_duplicate_names() -> None:
    registry = ToolRegistry()
    contract = build_contract("system.inspect_status")

    registry.register(contract)

    with pytest.raises(ValueError):
        registry.register(contract)


def test_registry_lists_contracts_in_name_order() -> None:
    registry = ToolRegistry()

    registry.register(build_contract("system.inspect_status"))
    registry.register(build_contract("notes.create"))

    names = [contract.name for contract in registry.list_contracts()]

    assert names == ["notes.create", "system.inspect_status"]