from .runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)
from .system_gpu import (
    execute_system_gpu,
    verify_system_gpu,
)
from .system_processes import (
    execute_system_processes,
    verify_system_processes,
)
from .system_recent_errors import (
    execute_system_recent_errors,
    verify_system_recent_errors,
)
from .system_resources import (
    execute_system_resources,
    verify_system_resources,
)
from .system_status import (
    execute_system_status,
    verify_system_status,
)
from .system_diagnostics import (
    execute_system_diagnostics,
    verify_system_diagnostics,
)

from .application_status import (
    execute_application_status,
    verify_application_status,
)

from .application_open import (
    execute_application_open,
    verify_application_open,
)

from .application_focus import (
    execute_application_focus,
    verify_application_focus,
)

from .file_list_directory import (
    execute_file_list_directory,
    verify_file_list_directory,
)

from .file_search import (
    execute_file_search,
    verify_file_search,
)

from .file_metadata import (
    execute_file_metadata,
    verify_file_metadata,
)

from .file_read_text import (
    execute_file_read_text,
    verify_file_read_text,
)

from .project_list import (
    execute_project_list,
    verify_project_list,
)

from .project_register import (
    execute_project_register,
    verify_project_register,
)

from .note_create import (
    execute_note_create,
    verify_note_create,
)
from .note_list import (
    execute_note_list,
    verify_note_list,
)
from .note_get import (
    execute_note_get,
    verify_note_get,
)
from .memory_list import (
    execute_memory_list,
    verify_memory_list,
)
from .memory_inspect import (
    execute_memory_inspect,
    verify_memory_inspect,
)
from .memory_remember import (
    execute_memory_remember,
    verify_memory_remember,
)

SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"
SYSTEM_RESOURCES_TOOL_NAME = "system.inspect_resources"
SYSTEM_GPU_TOOL_NAME = "system.inspect_gpu"
SYSTEM_PROCESSES_TOOL_NAME = "system.inspect_processes"
SYSTEM_RECENT_ERRORS_TOOL_NAME = (
    "system.inspect_recent_errors"
)
SYSTEM_DIAGNOSTICS_TOOL_NAME = (
    "system.inspect_diagnostics"
)
APPLICATION_STATUS_TOOL_NAME = (
    "applications.inspect_status"
)
APPLICATION_OPEN_TOOL_NAME = "applications.open"
APPLICATION_FOCUS_TOOL_NAME = (
    "applications.focus"
)
FILE_LIST_DIRECTORY_TOOL_NAME = (
    "files.list_directory"
)
FILE_SEARCH_TOOL_NAME = "files.search"

FILE_METADATA_TOOL_NAME = (
    "files.inspect_metadata"
)
FILE_READ_TEXT_TOOL_NAME = "files.read_text"

PROJECT_LIST_TOOL_NAME = "projects.list"

PROJECT_REGISTER_TOOL_NAME = (
    "projects.register"
)

NOTE_CREATE_TOOL_NAME = "notes.create"
NOTE_LIST_TOOL_NAME = "notes.list"
NOTE_GET_TOOL_NAME = "notes.get"
MEMORY_LIST_TOOL_NAME = "memory.list"
MEMORY_INSPECT_TOOL_NAME = "memory.inspect"
MEMORY_REMEMBER_TOOL_NAME = "memory.remember"

def register_builtin_tools() -> None:
    if tool_executor_registry.get(
        SYSTEM_STATUS_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_STATUS_TOOL_NAME,
            execute_system_status,
        )

    if tool_verifier_registry.get(
        SYSTEM_STATUS_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_STATUS_TOOL_NAME,
            verify_system_status,
        )

    if tool_executor_registry.get(
        SYSTEM_RESOURCES_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_RESOURCES_TOOL_NAME,
            execute_system_resources,
        )

    if tool_verifier_registry.get(
        SYSTEM_RESOURCES_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_RESOURCES_TOOL_NAME,
            verify_system_resources,
        )

    if tool_executor_registry.get(
        SYSTEM_GPU_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_GPU_TOOL_NAME,
            execute_system_gpu,
        )

    if tool_verifier_registry.get(
        SYSTEM_GPU_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_GPU_TOOL_NAME,
            verify_system_gpu,
        )

    if tool_executor_registry.get(
        SYSTEM_PROCESSES_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_PROCESSES_TOOL_NAME,
            execute_system_processes,
        )

    if tool_verifier_registry.get(
        SYSTEM_PROCESSES_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_PROCESSES_TOOL_NAME,
            verify_system_processes,
        )

    if tool_executor_registry.get(
        SYSTEM_RECENT_ERRORS_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_RECENT_ERRORS_TOOL_NAME,
            execute_system_recent_errors,
        )

    if tool_verifier_registry.get(
        SYSTEM_RECENT_ERRORS_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_RECENT_ERRORS_TOOL_NAME,
            verify_system_recent_errors,
        )

    if tool_executor_registry.get(
        SYSTEM_DIAGNOSTICS_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            SYSTEM_DIAGNOSTICS_TOOL_NAME,
            execute_system_diagnostics,
        )

    if tool_verifier_registry.get(
        SYSTEM_DIAGNOSTICS_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            SYSTEM_DIAGNOSTICS_TOOL_NAME,
            verify_system_diagnostics,
        )

    if tool_executor_registry.get(
        APPLICATION_STATUS_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            APPLICATION_STATUS_TOOL_NAME,
            execute_application_status,
        )

    if tool_verifier_registry.get(
        APPLICATION_STATUS_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            APPLICATION_STATUS_TOOL_NAME,
            verify_application_status,
        )

    if tool_executor_registry.get(
        APPLICATION_OPEN_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            APPLICATION_OPEN_TOOL_NAME,
            execute_application_open,
        )

    if tool_verifier_registry.get(
        APPLICATION_OPEN_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            APPLICATION_OPEN_TOOL_NAME,
            verify_application_open,
        )

    if tool_executor_registry.get(
        APPLICATION_FOCUS_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            APPLICATION_FOCUS_TOOL_NAME,
            execute_application_focus,
        )

    if tool_verifier_registry.get(
        APPLICATION_FOCUS_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            APPLICATION_FOCUS_TOOL_NAME,
            verify_application_focus,
        )

    if tool_executor_registry.get(
        FILE_LIST_DIRECTORY_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            FILE_LIST_DIRECTORY_TOOL_NAME,
            execute_file_list_directory,
        )

    if tool_verifier_registry.get(
        FILE_LIST_DIRECTORY_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            FILE_LIST_DIRECTORY_TOOL_NAME,
            verify_file_list_directory,
        )

    if tool_executor_registry.get(
        FILE_SEARCH_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            FILE_SEARCH_TOOL_NAME,
            execute_file_search,
        )

    if tool_verifier_registry.get(
        FILE_SEARCH_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            FILE_SEARCH_TOOL_NAME,
            verify_file_search,
        )

    if tool_executor_registry.get(
        FILE_METADATA_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            FILE_METADATA_TOOL_NAME,
            execute_file_metadata,
        )

    if tool_verifier_registry.get(
        FILE_METADATA_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            FILE_METADATA_TOOL_NAME,
            verify_file_metadata,
        )

    if tool_executor_registry.get(
        FILE_READ_TEXT_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            FILE_READ_TEXT_TOOL_NAME,
            execute_file_read_text,
        )

    if tool_verifier_registry.get(
        FILE_READ_TEXT_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            FILE_READ_TEXT_TOOL_NAME,
            verify_file_read_text,
        )

    if tool_executor_registry.get(
        PROJECT_LIST_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            PROJECT_LIST_TOOL_NAME,
            execute_project_list,
        )

    if tool_verifier_registry.get(
        PROJECT_LIST_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            PROJECT_LIST_TOOL_NAME,
            verify_project_list,
        )

    if tool_executor_registry.get(
        PROJECT_REGISTER_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            PROJECT_REGISTER_TOOL_NAME,
            execute_project_register,
        )

    if tool_verifier_registry.get(
        PROJECT_REGISTER_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            PROJECT_REGISTER_TOOL_NAME,
            verify_project_register,
        )

    if tool_executor_registry.get(
        NOTE_CREATE_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            NOTE_CREATE_TOOL_NAME,
            execute_note_create,
        )

    if tool_verifier_registry.get(
        NOTE_CREATE_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            NOTE_CREATE_TOOL_NAME,
            verify_note_create,
        )

    if tool_executor_registry.get(
        NOTE_LIST_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            NOTE_LIST_TOOL_NAME,
            execute_note_list,
        )

    if tool_verifier_registry.get(
        NOTE_LIST_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            NOTE_LIST_TOOL_NAME,
            verify_note_list,
        )

    if tool_executor_registry.get(
        NOTE_GET_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            NOTE_GET_TOOL_NAME,
            execute_note_get,
        )

    if tool_verifier_registry.get(
        NOTE_GET_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            NOTE_GET_TOOL_NAME,
            verify_note_get,
        )

    if tool_executor_registry.get(
        MEMORY_LIST_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            MEMORY_LIST_TOOL_NAME,
            execute_memory_list,
        )

    if tool_verifier_registry.get(
        MEMORY_LIST_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            MEMORY_LIST_TOOL_NAME,
            verify_memory_list,
        )

    if tool_executor_registry.get(
        MEMORY_INSPECT_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            MEMORY_INSPECT_TOOL_NAME,
            execute_memory_inspect,
        )

    if tool_verifier_registry.get(
        MEMORY_INSPECT_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            MEMORY_INSPECT_TOOL_NAME,
            verify_memory_inspect,
        )

    if tool_executor_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    ) is None:
        tool_executor_registry.register(
            MEMORY_REMEMBER_TOOL_NAME,
            execute_memory_remember,
        )

    if tool_verifier_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    ) is None:
        tool_verifier_registry.register(
            MEMORY_REMEMBER_TOOL_NAME,
            verify_memory_remember,
        )