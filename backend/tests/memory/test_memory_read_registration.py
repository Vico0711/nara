from jsonschema import Draft202012Validator

from app.tools.builtin import (
    MEMORY_INSPECT_TOOL_NAME,
    MEMORY_LIST_TOOL_NAME,
    register_builtin_tools,
)
from app.tools.contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolRiskLevel,
)
from app.tools.memory_inspect import (
    execute_memory_inspect,
    verify_memory_inspect,
)
from app.tools.memory_list import (
    execute_memory_list,
    verify_memory_list,
)
from app.tools.registry import tool_registry
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


def test_registers_read_only_memory_contracts() -> None:
    expected_actions = {
        MEMORY_LIST_TOOL_NAME: "list",
        MEMORY_INSPECT_TOOL_NAME: "inspect",
    }

    assert MEMORY_LIST_TOOL_NAME == "memory.list"
    assert MEMORY_INSPECT_TOOL_NAME == (
        "memory.inspect"
    )

    for tool_name, action in expected_actions.items():
        contract = tool_registry.get(tool_name)

        assert contract is not None
        assert contract.capability == "memory"
        assert contract.action == action
        assert (
            contract.risk_level
            == ToolRiskLevel.READ_ONLY
        )
        assert (
            contract.confirmation_mode
            == ConfirmationMode.NEVER
        )
        assert (
            contract.availability
            == ToolAvailability.AVAILABLE
        )
        assert contract.timeout_seconds == 10


def test_memory_list_contract_is_restricted() -> None:
    contract = tool_registry.get(
        MEMORY_LIST_TOOL_NAME
    )

    assert contract is not None

    Draft202012Validator.check_schema(
        contract.input_schema
    )
    Draft202012Validator.check_schema(
        contract.output_schema
    )

    assert contract.input_schema["required"] == []
    assert (
        contract.input_schema[
            "additionalProperties"
        ]
        is False
    )

    input_properties = contract.input_schema[
        "properties"
    ]

    assert input_properties["limit"]["minimum"] == 1
    assert input_properties["limit"]["maximum"] == 50
    assert input_properties["limit"]["default"] == 20

    item_schema = contract.output_schema[
        "properties"
    ]["memories"]["items"]

    assert "content" not in item_schema["properties"]
    assert item_schema["properties"][
        "sensitivity"
    ]["enum"] == ["standard"]
    assert item_schema["properties"][
        "scope_type"
    ]["enum"] == [
        "global",
        "personal",
    ]
    assert item_schema["properties"][
        "project_id"
    ] == {
        "type": "null",
    }
    assert (
        item_schema["additionalProperties"]
        is False
    )


def test_memory_inspect_contract_is_restricted() -> None:
    contract = tool_registry.get(
        MEMORY_INSPECT_TOOL_NAME
    )

    assert contract is not None

    Draft202012Validator.check_schema(
        contract.input_schema
    )
    Draft202012Validator.check_schema(
        contract.output_schema
    )

    assert contract.input_schema["required"] == [
        "memory_id"
    ]
    assert (
        contract.input_schema[
            "additionalProperties"
        ]
        is False
    )

    memory_options = contract.output_schema[
        "properties"
    ]["memory"]["anyOf"]

    memory_schema = memory_options[0]

    assert memory_options[1] == {
        "type": "null",
    }
    assert "content" in memory_schema["properties"]
    assert memory_schema["properties"][
        "sensitivity"
    ]["enum"] == ["standard"]
    assert memory_schema["properties"][
        "scope_type"
    ]["enum"] == [
        "global",
        "personal",
    ]
    assert memory_schema["properties"][
        "project_id"
    ] == {
        "type": "null",
    }
    assert (
        memory_schema["additionalProperties"]
        is False
    )


def test_registers_read_only_memory_handlers() -> None:
    register_builtin_tools()

    assert tool_executor_registry.get(
        MEMORY_LIST_TOOL_NAME
    ) is execute_memory_list

    assert tool_verifier_registry.get(
        MEMORY_LIST_TOOL_NAME
    ) is verify_memory_list

    assert tool_executor_registry.get(
        MEMORY_INSPECT_TOOL_NAME
    ) is execute_memory_inspect

    assert tool_verifier_registry.get(
        MEMORY_INSPECT_TOOL_NAME
    ) is verify_memory_inspect