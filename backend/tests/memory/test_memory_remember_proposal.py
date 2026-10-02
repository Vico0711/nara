from app.memory.remember_proposal import (
    prepare_memory_remember_arguments,
)
from app.memory.store import (
    MAX_MEMORY_SUMMARY_LENGTH,
)


def test_uses_exact_user_content() -> None:
    result = prepare_memory_remember_arguments(
        (
            "Recuerda que prefiero trabajar "
            "por la tarde."
        ),
        {
            "memory_type": "semantic",
            "summary": "Resumen inventado",
            "content": "Contenido inventado",
            "sensitivity": "standard",
        },
    )

    assert result == {
        "memory_type": "semantic",
        "summary": (
            "prefiero trabajar por la tarde."
        ),
        "content": (
            "prefiero trabajar por la tarde."
        ),
        "sensitivity": "standard",
    }


def test_accepts_restricted_model_metadata() -> None:
    result = prepare_memory_remember_arguments(
        (
            "Recuerda que ayer terminé la primera "
            "versión de NARA."
        ),
        {
            "memory_type": "episodic",
            "sensitivity": "sensitive",
            "topic": "  Desarrollo   de NARA  ",
        },
    )

    assert result == {
        "memory_type": "episodic",
        "summary": (
            "ayer terminé la primera versión "
            "de NARA."
        ),
        "content": (
            "ayer terminé la primera versión "
            "de NARA."
        ),
        "sensitivity": "sensitive",
        "topic": "Desarrollo de NARA",
    }


def test_defaults_invalid_model_metadata() -> None:
    result = prepare_memory_remember_arguments(
        "Recuerda que uso Python.",
        {
            "memory_type": "procedural",
            "sensitivity": "unknown",
            "topic": "",
            "unexpected": "ignored",
        },
    )

    assert result == {
        "memory_type": "semantic",
        "summary": "uso Python.",
        "content": "uso Python.",
        "sensitivity": "standard",
    }


def test_truncates_summary_without_changing_content(
) -> None:
    content = "x" * (
        MAX_MEMORY_SUMMARY_LENGTH + 25
    )

    result = prepare_memory_remember_arguments(
        f"Recuerda que {content}",
        {},
    )

    assert result is not None
    assert result["content"] == content
    assert len(result["summary"]) == (
        MAX_MEMORY_SUMMARY_LENGTH
    )
    assert result["summary"].endswith("…")


def test_rejects_message_without_memory_intent(
) -> None:
    assert (
        prepare_memory_remember_arguments(
            "Prefiero trabajar por la tarde.",
            {
                "memory_type": "semantic",
            },
        )
        is None
    )