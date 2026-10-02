from typing import Any

from .remember_intent import (
    requested_memory_content,
)
from .store import (
    MAX_MEMORY_SUMMARY_LENGTH,
    MAX_MEMORY_TOPIC_LENGTH,
)


_ALLOWED_MEMORY_TYPES = {
    "semantic",
    "episodic",
}

_ALLOWED_SENSITIVITIES = {
    "standard",
    "sensitive",
}


def _build_deterministic_summary(
    content: str,
) -> str:
    if len(content) <= MAX_MEMORY_SUMMARY_LENGTH:
        return content

    prefix = content[
        : MAX_MEMORY_SUMMARY_LENGTH - 1
    ].rstrip()

    if not prefix:
        return content[:MAX_MEMORY_SUMMARY_LENGTH]

    return f"{prefix}…"


def _normalize_model_choice(
    value: Any,
    *,
    allowed_values: set[str],
    default: str,
) -> str:
    if not isinstance(value, str):
        return default

    normalized = value.strip().lower()

    if normalized not in allowed_values:
        return default

    return normalized


def _normalize_optional_topic(
    value: Any,
) -> str | None:
    if not isinstance(value, str):
        return None

    normalized = " ".join(value.split())

    if (
        not normalized
        or len(normalized)
        > MAX_MEMORY_TOPIC_LENGTH
    ):
        return None

    return normalized


def prepare_memory_remember_arguments(
    message: str,
    model_arguments: Any,
) -> dict[str, Any] | None:
    content = requested_memory_content(message)

    if content is None:
        return None

    arguments = (
        model_arguments
        if isinstance(model_arguments, dict)
        else {}
    )

    memory_type = _normalize_model_choice(
        arguments.get("memory_type"),
        allowed_values=_ALLOWED_MEMORY_TYPES,
        default="semantic",
    )

    sensitivity = _normalize_model_choice(
        arguments.get("sensitivity"),
        allowed_values=_ALLOWED_SENSITIVITIES,
        default="standard",
    )

    topic = _normalize_optional_topic(
        arguments.get("topic")
    )

    prepared: dict[str, Any] = {
        "memory_type": memory_type,
        "summary": _build_deterministic_summary(
            content
        ),
        "content": content,
        "sensitivity": sensitivity,
    }

    if topic is not None:
        prepared["topic"] = topic

    return prepared