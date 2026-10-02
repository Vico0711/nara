import pytest

from app.memory.remember_intent import (
    has_memory_remember_intent,
    requested_memory_content,
)
from app.memory.store import (
    MAX_MEMORY_CONTENT_LENGTH,
)


@pytest.mark.parametrize(
    (
        "message",
        "expected_content",
    ),
    (
        (
            "Recuerda que prefiero trabajar "
            "por la tarde.",
            "prefiero trabajar por la tarde.",
        ),
        (
            "NARA, recuerda que mi color "
            "favorito es el azul.",
            "mi color favorito es el azul.",
        ),
        (
            "¿Puedes recordar que prefiero "
            "interfaces oscuras?",
            "prefiero interfaces oscuras",
        ),
        (
            "No olvides que no me gusta "
            "el café.",
            "no me gusta el café.",
        ),
        (
            "Guarda en tu memoria que trabajo "
            "mejor por la noche.",
            "trabajo mejor por la noche.",
        ),
        (
            "Por cierto, recuerda que estoy "
            "desarrollando NARA.",
            "estoy desarrollando NARA.",
        ),
        (
            "Por ahora no, recuerda que prefiero "
            "usar Python.",
            "prefiero usar Python.",
        ),
    ),
)
def test_detects_explicit_memory_request(
    message: str,
    expected_content: str,
) -> None:
    assert has_memory_remember_intent(
        message
    ) is True

    assert requested_memory_content(
        message
    ) == expected_content


@pytest.mark.parametrize(
    "message",
    (
        "¿Qué recuerdas de mí?",
        "Explícame cómo funciona tu memoria.",
        "No recuerdes que prefiero Python.",
        "Olvida que prefiero Python.",
        (
            "La frase «recuerda que» puede "
            "utilizarse como una instrucción."
        ),
        "¿Puedes recordar información?",
        "Guarda una nota sobre Python.",
        "Prefiero las interfaces oscuras.",
    ),
)
def test_ignores_non_persistence_requests(
    message: str,
) -> None:
    assert has_memory_remember_intent(
        message
    ) is False

    assert requested_memory_content(message) is None


@pytest.mark.parametrize(
    "message",
    (
        "Recuerda que.",
        "No olvides que",
        "Guarda en tu memoria:",
    ),
)
def test_rejects_memory_request_without_content(
    message: str,
) -> None:
    assert has_memory_remember_intent(
        message
    ) is False

    assert requested_memory_content(message) is None


def test_rejects_memory_request_with_second_operation(
) -> None:
    message = (
        "Recuerda que prefiero interfaces oscuras "
        "y muéstrame mis notas."
    )

    assert has_memory_remember_intent(
        message
    ) is False

    assert requested_memory_content(message) is None


def test_rejects_memory_content_above_limit() -> None:
    message = (
        "Recuerda que "
        + ("x" * (MAX_MEMORY_CONTENT_LENGTH + 1))
    )

    assert has_memory_remember_intent(
        message
    ) is False

    assert requested_memory_content(message) is None