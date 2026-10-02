import asyncio
import sqlite3

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from ..memory.embedding_store import (
    get_memory_embedding,
)
from ..memory.indexing import (
    MemoryIndexingOutcome,
    memory_indexing_service,
)
from ..memory.store import (
    MAX_MEMORY_CONTENT_LENGTH,
    MAX_MEMORY_SUMMARY_LENGTH,
    MAX_MEMORY_TOPIC_LENGTH,
    get_memory_record,
)
from .runtime import VerificationResult


MAX_VERIFICATION_AGE_SECONDS = 30

ALLOWED_MEMORY_TYPES = {
    "semantic",
    "episodic",
}

ALLOWED_SENSITIVITIES = {
    "standard",
    "sensitive",
}


def _normalize_required_text(
    value: Any,
    *,
    field_name: str,
    maximum_length: int,
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto."
        )

    normalized = value.strip()

    if not normalized:
        raise ValueError(
            f"{field_name} no puede estar vacío."
        )

    if len(normalized) > maximum_length:
        raise ValueError(
            f"{field_name} supera la longitud "
            "permitida."
        )

    return normalized


def _normalize_optional_topic(
    value: Any,
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(
            "topic debe ser texto o nulo."
        )

    normalized = value.strip()

    if not normalized:
        return None

    if len(normalized) > MAX_MEMORY_TOPIC_LENGTH:
        raise ValueError(
            "topic supera la longitud permitida."
        )

    return normalized


def _normalize_choice(
    value: Any,
    *,
    field_name: str,
    allowed_values: set[str],
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto."
        )

    normalized = value.strip().lower()

    if normalized not in allowed_values:
        allowed_text = ", ".join(
            sorted(allowed_values)
        )

        raise ValueError(
            f"{field_name} debe ser uno de estos "
            f"valores: {allowed_text}."
        )

    return normalized


def _prepare_memory_creation(
    arguments: dict[str, Any],
) -> tuple[
    str,
    str,
    str,
    str,
    str | None,
]:
    required_arguments = {
        "memory_type",
        "summary",
        "content",
        "sensitivity",
    }
    allowed_arguments = {
        *required_arguments,
        "topic",
    }

    if (
        not required_arguments.issubset(arguments)
        or not set(arguments).issubset(
            allowed_arguments
        )
    ):
        raise ValueError(
            "La solicitud de creación del recuerdo "
            "no tiene el formato permitido."
        )

    memory_type = _normalize_choice(
        arguments.get("memory_type"),
        field_name="memory_type",
        allowed_values=ALLOWED_MEMORY_TYPES,
    )
    summary = _normalize_required_text(
        arguments.get("summary"),
        field_name="summary",
        maximum_length=MAX_MEMORY_SUMMARY_LENGTH,
    )
    content = _normalize_required_text(
        arguments.get("content"),
        field_name="content",
        maximum_length=MAX_MEMORY_CONTENT_LENGTH,
    )
    sensitivity = _normalize_choice(
        arguments.get("sensitivity"),
        field_name="sensitivity",
        allowed_values=ALLOWED_SENSITIVITIES,
    )
    topic = _normalize_optional_topic(
        arguments.get("topic")
    )

    return (
        memory_type,
        summary,
        content,
        sensitivity,
        topic,
    )


def _build_memory_output(
    outcome: MemoryIndexingOutcome,
) -> dict[str, Any]:
    if outcome.status not in {
        "indexed",
        "unavailable",
    }:
        raise RuntimeError(
            "La creación produjo un estado de "
            "indexación inesperado."
        )

    memory = outcome.memory
    embedding = outcome.embedding

    return {
        "memory_id": memory["memory_id"],
        "memory_type": memory["memory_type"],
        "scope_type": memory["scope_type"],
        "project_id": memory["project_id"],
        "topic": memory["topic"],
        "summary": memory["summary"],
        "content": memory["content"],
        "confidence": memory["confidence"],
        "sensitivity": memory["sensitivity"],
        "confirmation_status": (
            memory["confirmation_status"]
        ),
        "is_active": memory["is_active"],
        "current_version": (
            memory["current_version"]
        ),
        "created_at": memory["created_at"],
        "updated_at": memory["updated_at"],
        "indexing_status": outcome.status,
        "indexing_detail": outcome.detail,
        "embedding_provider": (
            memory_indexing_service.provider
        ),
        "embedding_model": (
            memory_indexing_service.model
        ),
        "embedding_available": (
            embedding is not None
        ),
        "embedding_dimensions": (
            embedding["dimensions"]
            if embedding is not None
            else None
        ),
    }


async def execute_memory_remember(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    (
        memory_type,
        summary,
        content,
        sensitivity,
        topic,
    ) = _prepare_memory_creation(arguments)

    outcome = await (
        memory_indexing_service
        .create_and_index_memory(
            memory_type=memory_type,
            scope_type="personal",
            summary=summary,
            content=content,
            source_type="conversation",
            project_context_id=None,
            topic=topic,
            confidence=1.0,
            sensitivity=sensitivity,
            confirmation_status="confirmed",
            created_by="user",
        )
    )

    return _build_memory_output(outcome)


def _check_recent_timestamp(
    value: Any,
    issues: list[str],
) -> None:
    try:
        if not isinstance(value, str):
            raise TypeError

        created_at = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if (
            created_at.tzinfo is None
            or created_at.utcoffset() is None
        ):
            raise ValueError

        age_seconds = abs(
            (
                datetime.now(timezone.utc)
                - created_at.astimezone(
                    timezone.utc
                )
            ).total_seconds()
        )

        if (
            age_seconds
            > MAX_VERIFICATION_AGE_SECONDS
        ):
            issues.append(
                "El recuerdo no corresponde a una "
                "creación reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal del recuerdo no "
            "es válida."
        )


def _verify_memory_creation(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []
    persisted_memory = None
    persisted_embedding = None

    try:
        (
            requested_type,
            requested_summary,
            requested_content,
            requested_sensitivity,
            requested_topic,
        ) = _prepare_memory_creation(arguments)

        expected_fields = {
            "memory_type": requested_type,
            "scope_type": "personal",
            "project_id": None,
            "topic": requested_topic,
            "summary": requested_summary,
            "content": requested_content,
            "confidence": 1.0,
            "sensitivity": (
                requested_sensitivity
            ),
            "confirmation_status": "confirmed",
            "is_active": True,
            "current_version": 1,
        }

        for field_name, expected_value in (
            expected_fields.items()
        ):
            if (
                output.get(field_name)
                != expected_value
            ):
                issues.append(
                    "El campo "
                    f"{field_name} no coincide con "
                    "la solicitud confirmada."
                )
    except ValueError as error:
        issues.append(
            "La solicitud confirmada ya no es "
            f"válida: {error}"
        )

    memory_id = output.get("memory_id")

    try:
        if not isinstance(memory_id, str):
            raise TypeError

        UUID(memory_id)
    except (
        TypeError,
        ValueError,
        AttributeError,
    ):
        issues.append(
            "El identificador del recuerdo no es "
            "válido."
        )
    else:
        try:
            persisted_memory = get_memory_record(
                memory_id,
                active_only=False,
                include_expired=True,
            )
        except (
            sqlite3.Error,
            RuntimeError,
            ValueError,
        ):
            issues.append(
                "No fue posible consultar el "
                "recuerdo persistido."
            )

    if persisted_memory is None:
        issues.append(
            "El recuerdo no está presente en la "
            "base de datos."
        )
    else:
        persisted_fields = (
            "memory_id",
            "memory_type",
            "scope_type",
            "project_id",
            "topic",
            "summary",
            "content",
            "confidence",
            "sensitivity",
            "confirmation_status",
            "is_active",
            "current_version",
            "created_at",
            "updated_at",
        )

        if any(
            output.get(field_name)
            != persisted_memory.get(field_name)
            for field_name in persisted_fields
        ):
            issues.append(
                "El resultado no coincide con el "
                "recuerdo persistido."
            )

    if output.get("created_at") != output.get(
        "updated_at"
    ):
        issues.append(
            "Las fechas iniciales del recuerdo no "
            "coinciden."
        )

    _check_recent_timestamp(
        output.get("created_at"),
        issues,
    )

    indexing_status = output.get(
        "indexing_status"
    )
    embedding_provider = output.get(
        "embedding_provider"
    )
    embedding_model = output.get(
        "embedding_model"
    )

    if (
        not isinstance(embedding_provider, str)
        or not embedding_provider.strip()
        or not isinstance(embedding_model, str)
        or not embedding_model.strip()
    ):
        issues.append(
            "Los metadatos del embedding no son "
            "válidos."
        )
    elif isinstance(memory_id, str):
        try:
            persisted_embedding = (
                get_memory_embedding(
                    memory_id=memory_id,
                    version_number=1,
                    provider=embedding_provider,
                    model=embedding_model,
                )
            )
        except (
            sqlite3.Error,
            RuntimeError,
            ValueError,
        ):
            issues.append(
                "No fue posible consultar el "
                "embedding del recuerdo."
            )

    if indexing_status == "indexed":
        if (
            output.get("embedding_available")
            is not True
        ):
            issues.append(
                "El resultado no confirmó el "
                "embedding creado."
            )

        dimensions = output.get(
            "embedding_dimensions"
        )

        if (
            isinstance(dimensions, bool)
            or not isinstance(dimensions, int)
            or dimensions < 1
        ):
            issues.append(
                "La dimensión del embedding no es "
                "válida."
            )

        if persisted_embedding is None:
            issues.append(
                "El embedding no está presente en "
                "la base de datos."
            )
        elif (
            output.get("embedding_dimensions")
            != persisted_embedding["dimensions"]
        ):
            issues.append(
                "La dimensión informada no coincide "
                "con el embedding persistido."
            )

        if output.get("indexing_detail") is not None:
            issues.append(
                "Una indexación exitosa no debe "
                "incluir un detalle de error."
            )

    elif indexing_status == "unavailable":
        if (
            output.get("embedding_available")
            is not False
        ):
            issues.append(
                "El estado sin embedding no coincide "
                "con el resultado."
            )

        if (
            output.get("embedding_dimensions")
            is not None
        ):
            issues.append(
                "No debe informarse una dimensión "
                "sin embedding."
            )

        if persisted_embedding is not None:
            issues.append(
                "Se encontró un embedding pese al "
                "estado no disponible."
            )

        detail = output.get("indexing_detail")

        if (
            not isinstance(detail, str)
            or not detail.strip()
        ):
            issues.append(
                "El fallo de indexación no incluye "
                "un detalle válido."
            )

    else:
        issues.append(
            "El estado de indexación no es válido."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El recuerdo persistido fue verificado."
            if passed
            else (
                "La creación del recuerdo no superó "
                "la verificación."
            )
        ),
        evidence={
            "memory_id": memory_id,
            "database_record_found": (
                persisted_memory is not None
            ),
            "embedding_record_found": (
                persisted_embedding is not None
            ),
            "indexing_status": indexing_status,
            "issues": issues,
        },
    )


async def verify_memory_remember(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_memory_creation,
        arguments,
        output,
    )