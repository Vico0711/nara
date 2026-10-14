import pytest

from app.memory.read_intent import (
    has_memory_inspect_intent,
    has_memory_list_intent,
    requested_memory_id,
    requested_memory_inspect_arguments,
    requested_memory_list_arguments,
)
from app.schemas import ConversationMessage
from app.tool_intent_router import (
    MEMORY_INSPECT_TOOL_NAME,
    MEMORY_LIST_TOOL_NAME,
    MEMORY_REMEMBER_TOOL_NAME,
    select_tool_names,
)


MEMORY_ID = (
    "11111111-1111-4111-8111-111111111111"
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


@pytest.mark.parametrize(
    "message",
    (
        "Muéstrame mis memorias guardadas.",
        "Lista los recuerdos que tienes sobre mí.",
        "¿Qué recuerdos tienes guardados sobre mí?",
        "¿Cuáles son mis memorias guardadas?",
        "¿Qué recuerdas de mí?",
        (
            "Por ahora no, muéstrame mis recuerdos "
            "guardados."
        ),
    ),
)
def test_detects_memory_list_requests(
    message: str,
) -> None:
    assert has_memory_list_intent(message) is True


@pytest.mark.parametrize(
    "message",
    (
        "Explícame cómo listar mis memorias.",
        "¿Cómo puedo consultar mis recuerdos?",
        "No muestres mis memorias.",
        "No quiero ver mis recuerdos guardados.",
        "Recuerda que prefiero Visual Studio Code.",
        "¿Cuál es mi editor preferido?",
    ),
)
def test_rejects_non_list_memory_requests(
    message: str,
) -> None:
    assert has_memory_list_intent(message) is False


def test_builds_empty_memory_list_arguments() -> None:
    assert requested_memory_list_arguments(
        "Muéstrame mis memorias guardadas."
    ) == {}


@pytest.mark.parametrize(
    ("message", "expected"),
    (
        (
            (
                "Muéstrame las últimas 5 memorias "
                "semánticas."
            ),
            {
                "limit": 5,
                "memory_type": "semantic",
            },
        ),
        (
            "Lista 8 recuerdos episódicos.",
            {
                "limit": 8,
                "memory_type": "episodic",
            },
        ),
        (
            "Muéstrame mis memorias procedimentales.",
            {
                "memory_type": "procedural",
            },
        ),
    ),
)
def test_builds_filtered_memory_list_arguments(
    message: str,
    expected: dict[str, object],
) -> None:
    assert requested_memory_list_arguments(
        message
    ) == expected


@pytest.mark.parametrize(
    "message",
    (
        "Muéstrame las últimas 51 memorias.",
        (
            "Muéstrame mis recuerdos semánticos "
            "y episódicos."
        ),
    ),
)
def test_rejects_unsafe_memory_list_arguments(
    message: str,
) -> None:
    assert requested_memory_list_arguments(
        message
    ) is None


@pytest.mark.parametrize(
    "message",
    (
        (
            "Muéstrame la memoria con identificador "
            f"{MEMORY_ID}."
        ),
        (
            "Consulta el contenido de la memoria "
            f"{MEMORY_ID}."
        ),
        f"¿Qué contiene la memoria {MEMORY_ID}?",
    ),
)
def test_detects_memory_inspect_requests(
    message: str,
) -> None:
    assert (
        has_memory_inspect_intent(message)
        is True
    )
    assert has_memory_list_intent(message) is False


def test_extracts_normalized_memory_identifier() -> None:
    uppercase_id = MEMORY_ID.upper()

    assert requested_memory_id(
        f"Consulta la memoria {uppercase_id}."
    ) == MEMORY_ID


def test_builds_memory_inspect_arguments() -> None:
    message = (
        "Muéstrame la memoria con identificador "
        f"{MEMORY_ID}."
    )

    assert requested_memory_inspect_arguments(
        message
    ) == {
        "memory_id": MEMORY_ID,
    }


@pytest.mark.parametrize(
    "message",
    (
        "Muéstrame una memoria específica.",
        (
            "Explícame cómo consultar una memoria "
            f"como {MEMORY_ID}."
        ),
        f"Elimina la memoria {MEMORY_ID}.",
        f"No muestres la memoria {MEMORY_ID}.",
    ),
)
def test_rejects_invalid_memory_inspection(
    message: str,
) -> None:
    assert (
        has_memory_inspect_intent(message)
        is False
    )
    assert requested_memory_inspect_arguments(
        message
    ) is None


def test_selects_memory_list_tool() -> None:
    selected = select_tool_names(
        build_messages(
            "Por ahora no, muéstrame mis memorias."
        )
    )

    assert selected == (
        MEMORY_LIST_TOOL_NAME,
    )


def test_selects_memory_inspect_tool() -> None:
    selected = select_tool_names(
        build_messages(
            (
                "Consulta el contenido de la memoria "
                f"{MEMORY_ID}."
            )
        )
    )

    assert selected == (
        MEMORY_INSPECT_TOOL_NAME,
    )


def test_preserves_memory_remember_selection() -> None:
    selected = select_tool_names(
        build_messages(
            (
                "Recuerda que mi editor preferido "
                "es Visual Studio Code."
            )
        )
    )

    assert selected == (
        MEMORY_REMEMBER_TOOL_NAME,
    )