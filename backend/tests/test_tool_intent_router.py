from app.schemas import ConversationMessage
from app.tool_intent_router import (
    SYSTEM_GPU_TOOL_NAME,
    SYSTEM_RESOURCES_TOOL_NAME,
    SYSTEM_STATUS_TOOL_NAME,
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