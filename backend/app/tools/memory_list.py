import asyncio

from datetime import datetime, timezone
from typing import Any

from ..memory.context import (
    list_contextual_memory_records,
)
from ..memory.store import (
    MAX_MEMORY_TOPIC_LENGTH,
)
from .runtime import VerificationResult


DEFAULT_MEMORY_LIST_LIMIT = 20
MAX_MEMORY_LIST_LIMIT = 50
MAX_VERIFICATION_AGE_SECONDS = 30

ALLOWED_MEMORY_TYPES = {
    "semantic",
    "episodic",
    "procedural",
}


def _prepare_filters(
    arguments: dict[str, Any],
) -> tuple[int, str | None, str | None]:
    allowed_arguments = {
        "limit",
        "memory_type",
        "topic",
    }

    if not set(arguments).issubset(
        allowed_arguments
    ):
        raise ValueError(
            "La solicitud del listado de memorias "
            "no tiene el formato permitido."
        )

    limit = arguments.get(
        "limit",
        DEFAULT_MEMORY_LIST_LIMIT,
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_MEMORY_LIST_LIMIT
    ):
        raise ValueError(
            "El límite de memorias debe ser un "
            "entero entre 1 y 50."
        )

    memory_type = arguments.get("memory_type")

    if memory_type is not None:
        if not isinstance(memory_type, str):
            raise ValueError(
                "memory_type debe ser texto o nulo."
            )

        memory_type = memory_type.strip().lower()

        if memory_type not in ALLOWED_MEMORY_TYPES:
            raise ValueError(
                "memory_type debe ser semantic, "
                "episodic o procedural."
            )

    topic = arguments.get("topic")

    if topic is not None:
        if not isinstance(topic, str):
            raise ValueError(
                "topic debe ser texto o nulo."
            )

        topic = topic.strip()

        if not topic:
            topic = None
        elif len(topic) > MAX_MEMORY_TOPIC_LENGTH:
            raise ValueError(
                "topic supera la longitud permitida."
            )

    return limit, memory_type, topic


def _build_memory_summary(
    memory: dict[str, Any],
) -> dict[str, Any]:
    return {
        "memory_id": memory["memory_id"],
        "memory_type": memory["memory_type"],
        "scope_type": memory["scope_type"],
        "project_id": memory["project_id"],
        "topic": memory["topic"],
        "summary": memory["summary"],
        "sensitivity": memory["sensitivity"],
        "is_active": memory["is_active"],
        "current_version": (
            memory["current_version"]
        ),
        "created_at": memory["created_at"],
        "updated_at": memory["updated_at"],
    }


def _read_visible_memories(
    *,
    limit: int,
    memory_type: str | None,
    topic: str | None,
) -> list[dict[str, Any]]:
    memories = list_contextual_memory_records(
        project_context_id=None,
        memory_type=memory_type,
        topic=topic,
        sensitivity="standard",
        active_only=True,
        include_expired=False,
        limit=limit,
    )

    return [
        _build_memory_summary(memory)
        for memory in memories
    ]


def _collect_memory_list(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    (
        limit,
        memory_type,
        topic,
    ) = _prepare_filters(arguments)

    memories = _read_visible_memories(
        limit=limit,
        memory_type=memory_type,
        topic=topic,
    )

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "limit": limit,
        "memory_type": memory_type,
        "topic": topic,
        "memory_count": len(memories),
        "memories": memories,
    }


async def execute_memory_list(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_memory_list,
        arguments,
    )


def _check_recent_timestamp(
    value: Any,
    issues: list[str],
) -> None:
    try:
        if not isinstance(value, str):
            raise TypeError

        captured_at = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if (
            captured_at.tzinfo is None
            or captured_at.utcoffset() is None
        ):
            raise ValueError

        age_seconds = abs(
            (
                datetime.now(timezone.utc)
                - captured_at.astimezone(
                    timezone.utc
                )
            ).total_seconds()
        )

        if (
            age_seconds
            > MAX_VERIFICATION_AGE_SECONDS
        ):
            issues.append(
                "El listado de memorias no "
                "corresponde a una captura reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal del listado de "
            "memorias no es válida."
        )


def _verify_memory_list(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        (
            requested_limit,
            requested_memory_type,
            requested_topic,
        ) = _prepare_filters(arguments)
    except ValueError as error:
        requested_limit = None
        requested_memory_type = None
        requested_topic = None

        issues.append(
            "La solicitud del listado ya no es "
            f"válida: {error}"
        )

    if output.get("limit") != requested_limit:
        issues.append(
            "El límite reportado no coincide con "
            "la solicitud."
        )

    if (
        output.get("memory_type")
        != requested_memory_type
    ):
        issues.append(
            "El tipo de memoria reportado no "
            "coincide con la solicitud."
        )

    if output.get("topic") != requested_topic:
        issues.append(
            "El tema reportado no coincide con "
            "la solicitud."
        )

    _check_recent_timestamp(
        output.get("captured_at"),
        issues,
    )

    reported_memories = output.get("memories")

    if not isinstance(reported_memories, list):
        issues.append(
            "La colección de memorias no es válida."
        )
        reported_memories = []

    reported_count = output.get("memory_count")

    if (
        isinstance(reported_count, bool)
        or not isinstance(reported_count, int)
        or reported_count < 0
    ):
        issues.append(
            "La cantidad de memorias reportada no "
            "es válida."
        )
    elif reported_count != len(
        reported_memories
    ):
        issues.append(
            "La cantidad reportada no coincide con "
            "la colección de memorias."
        )

    observed_ids: set[str] = set()

    for memory in reported_memories:
        if not isinstance(memory, dict):
            issues.append(
                "El listado contiene una memoria "
                "con estructura no válida."
            )
            continue

        memory_id = memory.get("memory_id")

        if (
            not isinstance(memory_id, str)
            or not memory_id
        ):
            issues.append(
                "Una memoria no posee un "
                "identificador válido."
            )
        elif memory_id in observed_ids:
            issues.append(
                "El listado contiene una memoria "
                "duplicada."
            )
        else:
            observed_ids.add(memory_id)

        if "content" in memory:
            issues.append(
                "El listado expuso el contenido "
                "completo de una memoria."
            )

        if memory.get("is_active") is not True:
            issues.append(
                "El listado contiene una memoria "
                "que no está activa."
            )

        if (
            memory.get("sensitivity")
            != "standard"
        ):
            issues.append(
                "El listado contiene una memoria "
                "sensible."
            )

        if memory.get("scope_type") not in {
            "global",
            "personal",
        }:
            issues.append(
                "El listado contiene una memoria "
                "fuera del contexto permitido."
            )

        if memory.get("project_id") is not None:
            issues.append(
                "El listado expuso una memoria "
                "vinculada a un proyecto."
            )

        if not isinstance(
            memory.get("summary"),
            str,
        ):
            issues.append(
                "Una memoria no posee un resumen "
                "válido."
            )

    observed_memories = (
        _read_visible_memories(
            limit=requested_limit,
            memory_type=requested_memory_type,
            topic=requested_topic,
        )
        if requested_limit is not None
        else []
    )

    if reported_memories != observed_memories:
        issues.append(
            "Las memorias cambiaron o no coinciden "
            "con la segunda observación."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El listado de memorias fue verificado."
            if passed
            else (
                "El listado de memorias no superó "
                "la verificación."
            )
        ),
        evidence={
            "reported_memory_count": (
                reported_count
                if isinstance(
                    reported_count,
                    int,
                )
                and not isinstance(
                    reported_count,
                    bool,
                )
                else None
            ),
            "observed_memory_count": len(
                observed_memories
            ),
            "limit": requested_limit,
            "memory_type": requested_memory_type,
            "topic": requested_topic,
            "issues": issues,
        },
    )


async def verify_memory_list(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_memory_list,
        arguments,
        output,
    )