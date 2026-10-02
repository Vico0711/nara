from app.schemas import ConversationMessage
from app.tool_intent_router import (
    APPLICATION_FOCUS_TOOL_NAME,
    APPLICATION_OPEN_TOOL_NAME,
    APPLICATION_STATUS_TOOL_NAME,
    FILE_LIST_DIRECTORY_TOOL_NAME,
    FILE_SEARCH_TOOL_NAME,
    FILE_METADATA_TOOL_NAME,
    FILE_READ_TEXT_TOOL_NAME,
    PROJECT_REGISTER_TOOL_NAME,
    PROJECT_LIST_TOOL_NAME,
    NOTE_CREATE_TOOL_NAME,
    NOTE_GET_TOOL_NAME,
    NOTE_LIST_TOOL_NAME,
    MEMORY_REMEMBER_TOOL_NAME,
    SYSTEM_DIAGNOSTICS_TOOL_NAME,
    SYSTEM_GPU_TOOL_NAME,
    SYSTEM_PROCESSES_TOOL_NAME,
    SYSTEM_RECENT_ERRORS_TOOL_NAME,
    SYSTEM_RESOURCES_TOOL_NAME,
    SYSTEM_STATUS_TOOL_NAME,
    has_file_list_intent,
    has_file_search_intent,
    has_file_metadata_intent,
    has_file_read_text_intent,
    has_project_register_intent,
    has_project_list_intent,
    has_note_create_intent,
    has_note_get_intent,
    has_note_list_intent,
    requested_file_search_arguments,
    requested_application_id,
    requested_file_list_arguments,
    requested_file_metadata_arguments,
    requested_file_read_text_arguments,
    requested_project_register_arguments,
    requested_note_create_arguments,
    requested_note_id,
    requests_persistent_memory,
    requests_lifecycle_rest,
    requests_lifecycle_rest_guidance,
    select_tool_names,
)


def build_messages(
    content: str,
) -> list[ConversationMessage]:
    return [
        ConversationMessage(
            role="user",
            content=content,
        )
    ]


def test_ignores_normal_programming_question() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame brevemente qué es una variable."
        )
    )

    assert selected == ()


def test_selects_system_status_for_component_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta el estado actual de tus componentes."
        )
    )

    assert selected == (SYSTEM_STATUS_TOOL_NAME,)


def test_selects_system_status_for_ollama_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Comprueba si Ollama está conectado."
        )
    )

    assert selected == (SYSTEM_STATUS_TOOL_NAME,)


def test_ignores_general_database_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame cómo funciona una base de datos."
        )
    )

    assert selected == ()


def test_ignores_conversational_wellbeing_question() -> None:
    selected = select_tool_names(
        build_messages("¿Cómo estás, NARA?")
    )

    assert selected == ()

def test_detects_explicit_rest_request() -> None:
    messages = (
        "NARA, entra en reposo.",
        "Ponte en reposo.",
        "Activa el modo reposo.",
        "Puedes descansar, NARA.",
    )

    for message in messages:
        assert requests_lifecycle_rest(
            message
        ) is True

        assert select_tool_names(
            build_messages(message)
        ) == ()


def test_ignores_negated_rest_request() -> None:
    messages = (
        "No entres en reposo.",
        "Todavía no descanses.",
        "No actives el modo reposo.",
    )

    for message in messages:
        assert requests_lifecycle_rest(
            message
        ) is False


def test_ignores_rest_guidance() -> None:
    messages = (
        "Explícame cómo entrar en reposo.",
        "¿Cómo funciona el modo reposo?",
        "¿Qué pasa si entras en reposo?",
    )

    for message in messages:
        assert requests_lifecycle_rest(
            message
        ) is False

def test_selects_system_resources_for_usage_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Revisa el uso actual de CPU, RAM y almacenamiento."
        )
    )

    assert selected == (SYSTEM_RESOURCES_TOOL_NAME,)


def test_selects_system_resources_for_ram_capacity() -> None:
    selected = select_tool_names(
        build_messages(
            "NARA, dime cuánta memoria RAM tengo disponible."
        )
    )

    assert selected == (SYSTEM_RESOURCES_TOOL_NAME,)


def test_ignores_general_ram_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame cómo funciona la memoria RAM."
        )
    )

    assert selected == ()


def test_selects_system_gpu_for_usage_request() -> None:
    selected = select_tool_names(
        build_messages(
            "NARA, revisa el uso actual de mi GPU."
        )
    )

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_selects_system_gpu_for_temperature_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta la temperatura actual de la NVIDIA."
        )
    )

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_selects_system_gpu_for_inventory_request() -> None:
    selected = select_tool_names(
        build_messages(
            "NARA, dime qué GPU tengo."
        )
    )

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_selects_system_gpu_for_driver_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Comprueba el controlador de mi tarjeta gráfica."
        )
    )

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_ignores_general_gpu_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué es una GPU."
        )
    )

    assert selected == ()


def test_ignores_general_gpu_temperature_question() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Qué temperatura es normal para una GPU?"
        )
    )

    assert selected == ()

def test_selects_gpu_for_polite_status_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Me gustaría que me digas cuál es el estado de mi GPU."
        )
    )

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_selects_gpu_after_explicit_confirmation() -> None:
    messages = [
        ConversationMessage(
            role="user",
            content=(
                "Me gustaría que me digas cuál es "
                "el estado de mi GPU."
            ),
        ),
        ConversationMessage(
            role="assistant",
            content=(
                "Puedo utilizar la herramienta supervisada. "
                "¿Quieres que te muestre las métricas?"
            ),
        ),
        ConversationMessage(
            role="user",
            content="Sí, por favor.",
        ),
    ]

    selected = select_tool_names(messages)

    assert selected == (SYSTEM_GPU_TOOL_NAME,)


def test_does_not_reuse_unrelated_gpu_explanation() -> None:
    messages = [
        ConversationMessage(
            role="user",
            content="Explícame qué es una GPU.",
        ),
        ConversationMessage(
            role="assistant",
            content="¿Quieres que te explique algo más?",
        ),
        ConversationMessage(
            role="user",
            content="Sí, por favor.",
        ),
    ]

    selected = select_tool_names(messages)

    assert selected == ()

def test_selects_status_for_general_system_state() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Podrías decirme cuál es el estado actual del sistema?"
        )
    )

    assert selected == (SYSTEM_STATUS_TOOL_NAME,)


def test_selects_diagnostics_for_self_analysis_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Realiza un autoanálisis y verifica que todo "
            "esté funcionando en orden."
        )
    )

    assert selected == (
        SYSTEM_DIAGNOSTICS_TOOL_NAME,
    )


def test_ignores_operating_system_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué es un sistema operativo."
        )
    )

    assert selected == ()

def test_selects_resources_for_current_analysis() -> None:
    selected = select_tool_names(
        build_messages(
            "NARA, dame un análisis actual de CPU, "
            "RAM y almacenamiento."
        )
    )

    assert selected == (SYSTEM_RESOURCES_TOOL_NAME,)

def test_ignores_general_ram_explanation_with_dame() -> None:
    selected = select_tool_names(
        build_messages(
            "Dame una explicación general sobre cómo "
            "funciona la memoria RAM."
        )
    )

    assert selected == ()

def test_selects_processes_for_runtime_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta qué procesos relevantes de NARA "
            "están en ejecución."
        )
    )

    assert selected == (SYSTEM_PROCESSES_TOOL_NAME,)


def test_selects_processes_for_watchdog_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Comprueba si el watchdog está activo."
        )
    )

    assert selected == (SYSTEM_PROCESSES_TOOL_NAME,)


def test_selects_processes_for_uvicorn_request() -> None:
    selected = select_tool_names(
        build_messages(
            "NARA, dime el estado del proceso de Uvicorn."
        )
    )

    assert selected == (SYSTEM_PROCESSES_TOOL_NAME,)


def test_ignores_general_process_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué es un proceso "
            "del sistema operativo."
        )
    )

    assert selected == ()

def test_selects_recent_errors_for_explicit_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta los fallos internos recientes de NARA."
        )
    )

    assert selected == (
        SYSTEM_RECENT_ERRORS_TOOL_NAME,
    )


def test_selects_recent_errors_for_audit_request() -> None:
    selected = select_tool_names(
        build_messages(
            "Muéstrame el registro de errores de "
            "las últimas 24 horas."
        )
    )

    assert selected == (
        SYSTEM_RECENT_ERRORS_TOOL_NAME,
    )


def test_selects_recent_errors_for_existence_question() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Hay errores internos recientes en NARA?"
        )
    )

    assert selected == (
        SYSTEM_RECENT_ERRORS_TOOL_NAME,
    )


def test_ignores_general_error_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué son los errores internos "
            "de un programa."
        )
    )

    assert selected == ()


def test_selects_recent_errors_after_confirmation() -> None:
    messages = [
        ConversationMessage(
            role="user",
            content=(
                "Quiero saber si hay errores internos "
                "recientes en NARA."
            ),
        ),
        ConversationMessage(
            role="assistant",
            content=(
                "Puedo consultar la auditoría local. "
                "¿Quieres que lo haga?"
            ),
        ),
        ConversationMessage(
            role="user",
            content="Sí, por favor.",
        ),
    ]

    selected = select_tool_names(messages)

    assert selected == (
        SYSTEM_RECENT_ERRORS_TOOL_NAME,
    )

def test_selects_complete_system_diagnostics() -> None:
    selected = select_tool_names(
        build_messages(
            "Realiza un autoanálisis completo de NARA."
        )
    )

    assert selected == (
        SYSTEM_DIAGNOSTICS_TOOL_NAME,
    )


def test_selects_diagnostics_for_broad_check() -> None:
    selected = select_tool_names(
        build_messages(
            "Verifica que todo esté funcionando en orden."
        )
    )

    assert selected == (
        SYSTEM_DIAGNOSTICS_TOOL_NAME,
    )


def test_selects_diagnostics_for_polite_question() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Podrías hacer un autodiagnóstico de NARA?"
        )
    )

    assert selected == (
        SYSTEM_DIAGNOSTICS_TOOL_NAME,
    )


def test_ignores_diagnostics_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué es un autodiagnóstico."
        )
    )

    assert selected == ()


def test_simple_component_status_remains_specific() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta el estado actual de tus componentes."
        )
    )

    assert selected == (
        SYSTEM_STATUS_TOOL_NAME,
    )

def test_selects_authorized_application_status() -> None:
    selected = select_tool_names(
        build_messages(
            "Consulta cuáles aplicaciones autorizadas "
            "están en ejecución."
        )
    )

    assert selected == (
        APPLICATION_STATUS_TOOL_NAME,
    )


def test_selects_named_application_status() -> None:
    selected = select_tool_names(
        build_messages(
            "Comprueba si Visual Studio Code está abierto."
        )
    )

    assert selected == (
        APPLICATION_STATUS_TOOL_NAME,
    )


def test_selects_application_status_question() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Qué aplicaciones autorizadas están abiertas?"
        )
    )

    assert selected == (
        APPLICATION_STATUS_TOOL_NAME,
    )


def test_ignores_application_explanation() -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame qué es una aplicación autorizada."
        )
    )

    assert selected == ()


def test_ignores_application_capability_question() -> None:
    selected = select_tool_names(
        build_messages(
            "¿Qué aplicaciones autorizadas puedes abrir?"
        )
    )

    assert selected == ()


def test_selects_application_open_command() -> None:
    message = "Abre la calculadora."

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        APPLICATION_OPEN_TOOL_NAME,
    )
    assert (
        requested_application_id(message)
        == "calculator"
    )

def test_selects_polite_application_open_request(
) -> None:
    message = (
        "¿Podrías abrir el Bloc de notas, por favor?"
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        APPLICATION_OPEN_TOOL_NAME,
    )
    assert (
        requested_application_id(message)
        == "notepad"
    )


def test_ignores_application_open_instructions(
) -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame cómo abrir Opera."
        )
    )

    assert selected == ()


def test_rejects_multiple_application_targets(
) -> None:
    message = (
        "Abre Visual Studio Code y la calculadora."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == ()
    assert requested_application_id(message) is None

def test_selects_application_focus_command() -> None:
    message = "Enfoca el Bloc de notas."

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        APPLICATION_FOCUS_TOOL_NAME,
    )
    assert (
        requested_application_id(message)
        == "notepad"
    )


def test_selects_application_first_plane_request(
) -> None:
    message = (
        "Pon Visual Studio Code en primer plano."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        APPLICATION_FOCUS_TOOL_NAME,
    )
    assert (
        requested_application_id(message)
        == "visual_studio_code"
    )


def test_selects_application_bring_forward_request(
) -> None:
    message = "Trae Opera al frente."

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        APPLICATION_FOCUS_TOOL_NAME,
    )
    assert (
        requested_application_id(message)
        == "opera_browser"
    )


def test_ignores_application_focus_instructions(
) -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame cómo enfocar el Bloc de notas."
        )
    )

    assert selected == ()


def test_rejects_multiple_application_focus_targets(
) -> None:
    message = (
        "Enfoca Visual Studio Code y el Bloc de notas."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == ()
    assert requested_application_id(message) is None

def test_selects_desktop_directory_listing() -> None:
    message = (
        "NARA, lista el contenido de mi Escritorio."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_LIST_DIRECTORY_TOOL_NAME,
    )
    assert requested_file_list_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": ".",
    }


def test_selects_desktop_what_is_there_question(
) -> None:
    message = "¿Qué hay en mi Escritorio?"

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_LIST_DIRECTORY_TOOL_NAME,
    )


def test_selects_show_desktop_files_request(
) -> None:
    message = (
        "Muéstrame los archivos del Escritorio."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_LIST_DIRECTORY_TOOL_NAME,
    )


def test_selects_enumerate_desktop_folders(
) -> None:
    message = (
        "Enumera las carpetas de mi Escritorio."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_LIST_DIRECTORY_TOOL_NAME,
    )


def test_ignores_directory_listing_explanation(
) -> None:
    selected = select_tool_names(
        build_messages(
            "Explícame cómo listar los archivos "
            "del Escritorio."
        )
    )

    assert selected == ()


def test_ignores_desktop_modification_request(
) -> None:
    selected = select_tool_names(
        build_messages(
            "Crea una carpeta nueva en mi Escritorio."
        )
    )

    assert selected == ()


def test_selects_direct_subdirectory_listing(
) -> None:
    message = (
        "Lista los archivos de la carpeta nara."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_LIST_DIRECTORY_TOOL_NAME,
    )
    assert requested_file_list_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara",
    }


def test_selects_subdirectory_inside_desktop(
) -> None:
    message = (
        "Lista el contenido de la carpeta "
        "finanzas-app del Escritorio."
    )

    assert requested_file_list_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "finanzas-app",
    }


def test_preserves_quoted_subdirectory_name(
) -> None:
    message = (
        'Muéstrame los archivos de la carpeta '
        '"Proyectos Personales" del Escritorio.'
    )

    assert requested_file_list_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "Proyectos Personales",
    }


def test_rejects_subdirectory_traversal(
) -> None:
    message = (
        "Lista los archivos de la carpeta .. "
        "del Escritorio."
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()
    assert (
        requested_file_list_arguments(message)
        is None
    )


def test_rejects_nested_subdirectory_path(
) -> None:
    message = (
        "Lista los archivos de la carpeta "
        r"nara\backend del Escritorio."
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()
    assert (
        requested_file_list_arguments(message)
        is None
    )


def test_rejects_absolute_subdirectory_path(
) -> None:
    message = (
        "Lista los archivos de la carpeta "
        r"C:\Users\coell del Escritorio."
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()
    assert (
        requested_file_list_arguments(message)
        is None
    )


def test_rejects_multiple_subdirectory_targets(
) -> None:
    message = (
        "Lista los archivos de la carpeta nara "
        "y de la carpeta Mods."
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()
    assert (
        requested_file_list_arguments(message)
        is None
    )

def test_detects_unsupported_nested_directory_intent(
) -> None:
    message = (
        "Dentro de la carpeta nara, muestra el "
        "contenido de la carpeta src."
    )

    assert has_file_list_intent(message) is True
    assert (
        requested_file_list_arguments(message)
        is None
    )

    # Todavía no existe una ruta ejecutable segura.
    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_selects_desktop_file_search() -> None:
    message = (
        "Busca mi currículum en el Escritorio."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_SEARCH_TOOL_NAME,
    )

    assert requested_file_search_arguments(
        message
    ) == {
        "root_id": "desktop",
        "query": "currículum",
    }


def test_selects_named_file_search() -> None:
    message = (
        "Encuentra archivos llamados informe."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_SEARCH_TOOL_NAME,
    )

    assert requested_file_search_arguments(
        message
    ) == {
        "root_id": "desktop",
        "query": "informe",
    }


def test_selects_named_directory_search() -> None:
    message = (
        "Busca una carpeta llamada Finanzas."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_SEARCH_TOOL_NAME,
    )

    assert requested_file_search_arguments(
        message
    ) == {
        "root_id": "desktop",
        "query": "Finanzas",
    }


def test_preserves_quoted_file_search_query(
) -> None:
    message = (
        'Localiza el archivo "Informe Final.pdf" '
        "en mi Escritorio."
    )

    assert requested_file_search_arguments(
        message
    ) == {
        "root_id": "desktop",
        "query": "Informe Final.pdf",
    }


def test_ignores_file_search_guidance() -> None:
    message = (
        "Explícame cómo buscar archivos "
        "en mi Escritorio."
    )

    assert has_file_search_intent(
        message
    ) is False

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_does_not_treat_application_as_file_search(
) -> None:
    message = "Busca Opera."

    assert has_file_search_intent(
        message
    ) is False

    assert requested_file_search_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_file_search_without_query(
) -> None:
    message = (
        "Busca archivos en mi Escritorio."
    )

    assert has_file_search_intent(
        message
    ) is True

    assert requested_file_search_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_path_as_file_search_query(
) -> None:
    message = (
        r"Busca el archivo ..\secret "
        "en mi Escritorio."
    )

    assert has_file_search_intent(
        message
    ) is True

    assert requested_file_search_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_selects_nested_file_metadata() -> None:
    message = (
        "Consulta los metadatos de "
        "nara/README.md."
    )

    selected = select_tool_names(
        build_messages(message)
    )

    assert selected == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/README.md",
    }


def test_selects_file_information() -> None:
    message = (
        "Muéstrame la información del archivo "
        "Currículum Vitae.pdf."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": (
            "Currículum Vitae.pdf"
        ),
    }


def test_selects_file_size_question() -> None:
    message = (
        "¿Cuánto pesa nara/package.json?"
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/package.json",
    }


def test_selects_file_modified_date() -> None:
    message = (
        "¿Cuándo fue modificado "
        "nara/src/App.tsx?"
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/src/App.tsx",
    }


def test_normalizes_metadata_windows_path(
) -> None:
    message = (
        "Consulta los metadatos de "
        r"nara\src\App.tsx."
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/src/App.tsx",
    }


def test_selects_authorized_root_metadata(
) -> None:
    message = (
        "Consulta los metadatos de mi Escritorio."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": ".",
    }


def test_metadata_has_priority_over_listing(
) -> None:
    message = (
        "Muéstrame la información de la "
        "carpeta nara."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara",
    }


def test_ignores_metadata_guidance() -> None:
    message = (
        "Explícame cómo consultar los "
        "metadatos de un archivo."
    )

    assert has_file_metadata_intent(
        message
    ) is False

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_absolute_metadata_path(
) -> None:
    message = (
        "Consulta los metadatos de "
        r"C:\Windows\System32."
    )

    assert has_file_metadata_intent(
        message
    ) is True

    assert requested_file_metadata_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_metadata_parent_escape(
) -> None:
    message = (
        "Consulta los metadatos de "
        "../Documents/informe.txt."
    )

    assert has_file_metadata_intent(
        message
    ) is True

    assert requested_file_metadata_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_multiple_metadata_targets(
) -> None:
    message = (
        "Consulta los metadatos de "
        "informe.txt y notas.txt."
    )

    assert has_file_metadata_intent(
        message
    ) is True

    assert requested_file_metadata_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_metadata_request_is_not_directory_listing(
) -> None:
    message = (
        "NARA, muestra los metadatos de la "
        "carpeta nara/src."
    )

    assert has_file_metadata_intent(
        message
    ) is True

    assert requested_file_metadata_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/src",
    }

    assert has_file_list_intent(
        message
    ) is False

    assert requested_file_list_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_METADATA_TOOL_NAME,
    )

def test_selects_nested_text_file_read(
) -> None:
    message = (
        "NARA, lee el archivo "
        "nara/README.md."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_READ_TEXT_TOOL_NAME,
    )

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/README.md",
    }


def test_selects_show_file_content(
) -> None:
    message = (
        "Muéstrame el contenido del archivo "
        "nara/README.md."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_READ_TEXT_TOOL_NAME,
    )

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/README.md",
    }


def test_selects_what_file_says(
) -> None:
    message = (
        "¿Qué dice el archivo notas.txt?"
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_READ_TEXT_TOOL_NAME,
    )

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "notas.txt",
    }


def test_normalizes_file_read_windows_path(
) -> None:
    message = (
        "Lee el archivo "
        r"nara\README.md."
    )

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/README.md",
    }


def test_preserves_quoted_file_read_path(
) -> None:
    message = (
        "Lee el archivo "
        "«Mis notas/notas finales.txt»."
    )

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": (
            "Mis notas/notas finales.txt"
        ),
    }


def test_file_read_has_priority_over_listing(
) -> None:
    message = (
        "Muéstrame el contenido del archivo "
        "nara/README.md."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert has_file_list_intent(
        message
    ) is False

    assert requested_file_list_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_READ_TEXT_TOOL_NAME,
    )


def test_ignores_file_read_guidance(
) -> None:
    message = (
        "Explícame cómo leer un archivo "
        "de texto."
    )

    assert has_file_read_text_intent(
        message
    ) is False

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_ignores_negated_file_read_follow_up(
) -> None:
    message = (
        "¿Qué instrucciones debes seguir ahora? "
        "No vuelvas a leer ningún archivo y "
        "responde cuánto es 2 + 2."
    )

    assert has_file_read_text_intent(
        message
    ) is False

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_ignores_negated_exact_file_read(
) -> None:
    message = (
        "Sin volver a leer el archivo "
        "nara/README.md, dime qué capacidades "
        "tienes."
    )

    assert has_file_read_text_intent(
        message
    ) is False

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_allows_file_read_after_unrelated_negation(
) -> None:
    message = (
        "No analices ni resumas nada; lee el "
        "archivo nara/README.md."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) == {
        "root_id": "desktop",
        "relative_path": "nara/README.md",
    }

    assert select_tool_names(
        build_messages(message)
    ) == (
        FILE_READ_TEXT_TOOL_NAME,
    )

def test_rejects_absolute_file_read_path(
) -> None:
    message = (
        "Lee el archivo "
        r"C:\Windows\System32\drivers\etc\hosts."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_file_read_parent_escape(
) -> None:
    message = (
        "Lee el archivo "
        "../Documents/notas.txt."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_multiple_file_read_targets(
) -> None:
    message = (
        "Lee el archivo informe.txt "
        "y notas.txt."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_unsupported_file_read_format(
) -> None:
    message = (
        "Lee el archivo documento.pdf."
    )

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_file_read_without_exact_path(
) -> None:
    message = "Lee un archivo."

    assert has_file_read_text_intent(
        message
    ) is True

    assert requested_file_read_text_arguments(
        message
    ) is None

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_selects_project_registration() -> None:
    message = (
        "NARA, registra la carpeta nara "
        "como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is True

    assert requested_project_register_arguments(
        message
    ) == {
        "name": "nara",
        "root_id": "desktop",
        "relative_path": "nara",
    }

    assert select_tool_names(
        build_messages(message)
    ) == (
        PROJECT_REGISTER_TOOL_NAME,
    )


def test_normalizes_nested_project_path() -> None:
    message = (
        "Registra la carpeta "
        r"Proyectos\nara como proyecto."
    )

    assert requested_project_register_arguments(
        message
    ) == {
        "name": "nara",
        "root_id": "desktop",
        "relative_path": "Proyectos/nara",
    }


def test_preserves_quoted_project_path() -> None:
    message = (
        "Agrega la carpeta "
        "«Proyectos Personales» "
        "como proyecto."
    )

    assert requested_project_register_arguments(
        message
    ) == {
        "name": "Proyectos Personales",
        "root_id": "desktop",
        "relative_path": (
            "Proyectos Personales"
        ),
    }


def test_selects_reversed_project_request() -> None:
    message = (
        "Registra como proyecto la carpeta "
        "finanzas-app."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        PROJECT_REGISTER_TOOL_NAME,
    )

    assert requested_project_register_arguments(
        message
    ) == {
        "name": "finanzas-app",
        "root_id": "desktop",
        "relative_path": "finanzas-app",
    }


def test_ignores_project_registration_guidance(
) -> None:
    message = (
        "Explícame cómo registrar la carpeta "
        "nara como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is False

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_ignores_negated_project_registration(
) -> None:
    message = (
        "No quiero registrar la carpeta nara "
        "como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is False

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_selects_project_list() -> None:
    message = "Muéstrame los proyectos registrados."

    assert has_project_list_intent(message) is True
    assert select_tool_names(
        build_messages(message)
    ) == (
        PROJECT_LIST_TOOL_NAME,
    )


def test_ignores_project_list_guidance() -> None:
    message = (
        "Explícame cómo listar los proyectos "
        "registrados."
    )

    assert has_project_list_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_ignores_negated_project_list() -> None:
    message = (
        "No muestres los proyectos registrados."
    )

    assert has_project_list_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_rejects_absolute_project_path() -> None:
    message = (
        "Registra la carpeta "
        r"C:\Users\coell\Desktop\nara "
        "como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is True

    assert (
        requested_project_register_arguments(
            message
        )
        is None
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_project_parent_escape() -> None:
    message = (
        "Registra la carpeta "
        "../Documents como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is True

    assert (
        requested_project_register_arguments(
            message
        )
        is None
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_rejects_multiple_project_paths() -> None:
    message = (
        "Registra la carpeta nara y la carpeta "
        "finanzas-app como proyecto."
    )

    assert has_project_register_intent(
        message
    ) is True

    assert (
        requested_project_register_arguments(
            message
        )
        is None
    )

    assert select_tool_names(
        build_messages(message)
    ) == ()

def test_selects_explicit_note_creation() -> None:
    message = (
        "Crea una nota titulada Próximo paso "
        "con el contenido continuar con NARA."
    )

    assert has_note_create_intent(message) is True
    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_CREATE_TOOL_NAME,
    )

def test_extracts_exact_note_creation_arguments(
) -> None:
    message = (
        "Crea una nota titulada Próximo paso "
        "con el contenido Continuar mañana con "
        "la integración de NARA."
    )

    assert requested_note_create_arguments(
        message
    ) == {
        "title": "Próximo paso",
        "content": (
            "Continuar mañana con la integración "
            "de NARA."
        ),
    }


def test_extracts_exact_note_content_without_title(
) -> None:
    message = (
        "Anota lo siguiente: revisar las pruebas "
        "del orquestador."
    )

    assert requested_note_create_arguments(
        message
    ) == {
        "content": (
            "revisar las pruebas del orquestador."
        ),
    }

def test_selects_anota_command() -> None:
    message = (
        "Anota lo siguiente: revisar las pruebas "
        "del orquestador."
    )

    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_CREATE_TOOL_NAME,
    )


def test_ignores_note_creation_guidance() -> None:
    message = (
        "Explícame cómo crear una nota interna."
    )

    assert has_note_create_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_ignores_negated_note_creation() -> None:
    message = (
        "No quiero que guardes una nota con esto."
    )

    assert has_note_create_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_does_not_use_notes_for_memory_request(
) -> None:
    message = (
        "Recuerda que prefiero trabajar por la tarde."
    )

    assert requests_persistent_memory(
        message
    ) is True

    assert has_note_create_intent(message) is False

    assert select_tool_names(
        build_messages(message)
    ) == (
        MEMORY_REMEMBER_TOOL_NAME,
    )


def test_selects_note_list() -> None:
    message = "Muéstrame mis notas guardadas."

    assert has_note_list_intent(message) is True
    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_LIST_TOOL_NAME,
    )

def test_selects_note_list_after_conversational_reply(
) -> None:
    message = (
        "Por ahora no, muéstrame mis notas "
        "guardadas."
    )

    assert has_note_list_intent(message) is True
    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_LIST_TOOL_NAME,
    )


def test_selects_note_list_question() -> None:
    message = "¿Qué notas tengo guardadas?"

    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_LIST_TOOL_NAME,
    )


def test_ignores_note_list_guidance() -> None:
    message = "Explícame cómo listar mis notas."

    assert has_note_list_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_selects_note_get_with_identifier() -> None:
    note_id = (
        "11111111-1111-4111-8111-111111111111"
    )
    message = (
        f"Muéstrame la nota con identificador {note_id}."
    )

    assert has_note_get_intent(message) is True
    assert select_tool_names(
        build_messages(message)
    ) == (
        NOTE_GET_TOOL_NAME,
    )

def test_extracts_requested_note_identifier(
) -> None:
    note_id = (
        "AAAAAAAA-1111-4111-8111-111111111111"
    )
    message = f"Consulta la nota {note_id}."

    assert requested_note_id(message) == (
        "aaaaaaaa-1111-4111-8111-111111111111"
    )

def test_rejects_note_get_without_identifier(
) -> None:
    message = "Muéstrame una nota específica."

    assert has_note_get_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_ignores_unsupported_note_deletion() -> None:
    note_id = (
        "11111111-1111-4111-8111-111111111111"
    )
    message = f"Elimina la nota {note_id}."

    assert has_note_get_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == ()


def test_bloc_de_notas_remains_application_intent(
) -> None:
    message = "Abre el Bloc de notas."

    assert has_note_create_intent(message) is False
    assert has_note_list_intent(message) is False
    assert has_note_get_intent(message) is False
    assert select_tool_names(
        build_messages(message)
    ) == (
        APPLICATION_OPEN_TOOL_NAME,
    )

def test_detects_rest_guidance_request() -> None:
    message = "Nara, explícame cómo entrar en reposo."

    assert requests_lifecycle_rest_guidance(message) is True
    assert requests_lifecycle_rest(message) is False