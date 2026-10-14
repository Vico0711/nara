import asyncio

from datetime import datetime, timezone
from typing import Any

from ..memory.context import (
    get_contextual_memory_record,
)
from .runtime import VerificationResult


MAX_MEMORY_ID_LENGTH = 128
MAX_VERIFICATION_AGE_SECONDS = 30


def _prepare_memory_id(
    arguments: dict[str, Any],
) -> str:
    if set(arguments) != {"memory_id"}:
        raise ValueError(
            "La solicitud de inspección de la "
            "memoria no tiene el formato permitido."
        )

    memory_id = arguments.get("memory_id")

    if not isinstance(memory_id, str):
        raise ValueError(
            "El identificador de la memoria debe "
            "ser texto."
        )

    normalized = memory_id.strip()

    if not normalized:
        raise ValueError(
            "El identificador de la memoria no "
            "puede estar vacío."
        )

    if len(normalized) > MAX_MEMORY_ID_LENGTH:
        raise ValueError(
            "El identificador de la memoria supera "
            "la longitud permitida."
        )

    return normalized


def _build_memory_detail(
    memory: dict[str, Any],
) -> dict[str, Any]:
    return {
        "memory_id": memory["memory_id"],
        "memory_type": memory["memory_type"],
        "scope_type": memory["scope_type"],
        "project_id": memory["project_id"],
        "topic": memory["topic"],
        "source_type": memory["source_type"],
        "confidence": memory["confidence"],
        "sensitivity": memory["sensitivity"],
        "confirmation_status": (
            memory["confirmation_status"]
        ),
        "expires_at": memory["expires_at"],
        "is_active": memory["is_active"],
        "current_version": (
            memory["current_version"]
        ),
        "summary": memory["summary"],
        "content": memory["content"],
        "change_kind": memory["change_kind"],
        "change_reason": (
            memory["change_reason"]
        ),
        "created_by": memory["created_by"],
        "created_at": memory["created_at"],
        "updated_at": memory["updated_at"],
        "version_created_at": (
            memory["version_created_at"]
        ),
    }


def _read_visible_memory(
    memory_id: str,
) -> dict[str, Any] | None:
    memory = get_contextual_memory_record(
        memory_id,
        project_context_id=None,
        active_only=True,
        include_expired=False,
    )

    if memory is None:
        return None

    if memory["sensitivity"] != "standard":
        return None

    return _build_memory_detail(memory)


def _collect_memory(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    memory_id = _prepare_memory_id(arguments)
    memory = _read_visible_memory(memory_id)

    return {
        "checked_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "memory_id": memory_id,
        "found": memory is not None,
        "memory": memory,
    }


async def execute_memory_inspect(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_memory,
        arguments,
    )


def _check_recent_timestamp(
    value: Any,
    issues: list[str],
) -> None:
    try:
        if not isinstance(value, str):
            raise TypeError

        checked_at = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if (
            checked_at.tzinfo is None
            or checked_at.utcoffset() is None
        ):
            raise ValueError

        age_seconds = abs(
            (
                datetime.now(timezone.utc)
                - checked_at.astimezone(
                    timezone.utc
                )
            ).total_seconds()
        )

        if (
            age_seconds
            > MAX_VERIFICATION_AGE_SECONDS
        ):
            issues.append(
                "La inspección de la memoria no "
                "corresponde a una observación "
                "reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal de la inspección "
            "no es válida."
        )


def _verify_memory_inspect(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        requested_memory_id = (
            _prepare_memory_id(arguments)
        )
    except ValueError as error:
        requested_memory_id = None

        issues.append(
            "La solicitud de inspección ya no es "
            f"válida: {error}"
        )

    if (
        output.get("memory_id")
        != requested_memory_id
    ):
        issues.append(
            "El identificador reportado no coincide "
            "con la solicitud."
        )

    _check_recent_timestamp(
        output.get("checked_at"),
        issues,
    )

    reported_found = output.get("found")

    if not isinstance(reported_found, bool):
        issues.append(
            "El resultado no indica correctamente "
            "si la memoria fue encontrada."
        )

    reported_memory = output.get("memory")

    if (
        reported_memory is not None
        and not isinstance(
            reported_memory,
            dict,
        )
    ):
        issues.append(
            "La memoria reportada no tiene una "
            "estructura válida."
        )

    observed_memory = (
        _read_visible_memory(
            requested_memory_id
        )
        if requested_memory_id is not None
        else None
    )
    observed_found = observed_memory is not None

    if reported_found != observed_found:
        issues.append(
            "El estado de la inspección no coincide "
            "con la segunda observación."
        )

    if reported_memory != observed_memory:
        issues.append(
            "La memoria reportada cambió o no "
            "coincide con la segunda observación."
        )

    if isinstance(reported_memory, dict):
        if (
            reported_memory.get("memory_id")
            != requested_memory_id
        ):
            issues.append(
                "La memoria reportada posee otro "
                "identificador."
            )

        if (
            reported_memory.get("is_active")
            is not True
        ):
            issues.append(
                "La inspección reportó una memoria "
                "que no está activa."
            )

        if (
            reported_memory.get("sensitivity")
            != "standard"
        ):
            issues.append(
                "La inspección expuso una memoria "
                "sensible."
            )

        if (
            reported_memory.get("scope_type")
            not in {"global", "personal"}
        ):
            issues.append(
                "La inspección expuso una memoria "
                "fuera del contexto permitido."
            )

        if (
            reported_memory.get("project_id")
            is not None
        ):
            issues.append(
                "La inspección expuso una memoria "
                "vinculada a un proyecto."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "La inspección de la memoria fue "
            "verificada."
            if passed
            else (
                "La inspección de la memoria no "
                "superó la verificación."
            )
        ),
        evidence={
            "memory_id": requested_memory_id,
            "reported_found": (
                reported_found
                if isinstance(
                    reported_found,
                    bool,
                )
                else None
            ),
            "observed_found": observed_found,
            "issues": issues,
        },
    )


async def verify_memory_inspect(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_memory_inspect,
        arguments,
        output,
    )