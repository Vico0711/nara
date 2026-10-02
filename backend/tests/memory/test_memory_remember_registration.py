from jsonschema import Draft202012Validator

from app.tools.builtin import (
    MEMORY_REMEMBER_TOOL_NAME,
    register_builtin_tools,
)
from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolRiskLevel,
)
from app.tools.memory_remember import (
    execute_memory_remember,
    verify_memory_remember,
)
from app.tools.registry import tool_registry
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


def test_registers_memory_remember_contract() -> None:
    contract = tool_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    )

    assert MEMORY_REMEMBER_TOOL_NAME == (
        "memory.remember"
    )
    assert contract is not None
    assert contract.capability == "memory"
    assert contract.action == "remember"
    assert contract.risk_level == ToolRiskLevel.LOW
    assert (
        contract.confirmation_mode
        == ConfirmationMode.ALWAYS
    )
    assert (
        contract.availability
        == ToolAvailability.AVAILABLE
    )
    assert contract.timeout_seconds == 30


def test_memory_remember_contract_is_restricted() -> None:
    contract = tool_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    )

    assert contract is not None

    Draft202012Validator.check_schema(
        contract.input_schema
    )
    Draft202012Validator.check_schema(
        contract.output_schema
    )

    assert set(
        contract.input_schema["required"]
    ) == {
        "memory_type",
        "summary",
        "content",
        "sensitivity",
    }
    assert (
        contract.input_schema[
            "additionalProperties"
        ]
        is False
    )

    input_properties = contract.input_schema[
        "properties"
    ]

    assert input_properties["memory_type"][
        "enum"
    ] == [
        "semantic",
        "episodic",
    ]
    assert input_properties["sensitivity"][
        "enum"
    ] == [
        "standard",
        "sensitive",
    ]

    output_properties = contract.output_schema[
        "properties"
    ]

    assert output_properties["scope_type"][
        "enum"
    ] == ["personal"]
    assert output_properties[
        "confirmation_status"
    ]["enum"] == ["confirmed"]
    assert output_properties["project_id"] == {
        "type": "null",
    }
    assert output_properties["indexing_status"][
        "enum"
    ] == [
        "indexed",
        "unavailable",
    ]
    assert (
        contract.output_schema[
            "additionalProperties"
        ]
        is False
    )


def test_registers_memory_remember_handlers() -> None:
    register_builtin_tools()

    assert tool_executor_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    ) is execute_memory_remember

    assert tool_verifier_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    ) is verify_memory_remember