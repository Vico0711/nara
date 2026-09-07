from .runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)
from .system_status import (
    execute_system_status,
    verify_system_status,
)


SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"


def register_builtin_tools() -> None:
    if tool_executor_registry.get(SYSTEM_STATUS_TOOL_NAME) is None:
        tool_executor_registry.register(
            SYSTEM_STATUS_TOOL_NAME,
            execute_system_status,
        )

    if tool_verifier_registry.get(SYSTEM_STATUS_TOOL_NAME) is None:
        tool_verifier_registry.register(
            SYSTEM_STATUS_TOOL_NAME,
            verify_system_status,
        )