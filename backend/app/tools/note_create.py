import asyncio
import sqlite3
from datetime import datetime, timezone
from typing import Any

from .. import database
from .runtime import VerificationResult


MAX_VERIFICATION_AGE_SECONDS = 30


def _normalize_title(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(
            "El título de la nota debe ser una cadena."
        )

    normalized = value.strip()

    if not normalized:
        raise ValueError(
            "El título de la nota no puede estar vacío."
        )

    if len(normalized) > database.MAX_NOTE_TITLE_LENGTH:
        raise ValueError(
            "El título de la nota supera la longitud "
            "permitida."
        )

    return normalized


def _normalize_content(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(
            "El contenido de la nota debe ser una cadena."
        )

    normalized = value.strip()

    if not normalized:
        raise ValueError(
            "El contenido de la nota no puede estar vacío."
        )

    if len(normalized) > database.MAX_NOTE_CONTENT_LENGTH:
        raise ValueError(
            "El contenido de la nota supera la longitud "
            "permitida."
        )

    return normalized


def _prepare_note_creation(
    arguments: dict[str, Any],
) -> tuple[str, str]:
    required_arguments = {
        "title",
        "content",
    }

    if set(arguments) != required_arguments:
        raise ValueError(
            "La solicitud de creación de la nota no "
            "tiene el formato permitido."
        )

    return (
        _normalize_title(arguments.get("title")),
        _normalize_content(arguments.get("content")),
    )


def _create_note(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    title, content = _prepare_note_creation(arguments)

    return database.create_note_record(
        title=title,
        content=content,
    )


async def execute_note_create(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _create_note,
        arguments,
    )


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
                - created_at.astimezone(timezone.utc)
            ).total_seconds()
        )

        if age_seconds > MAX_VERIFICATION_AGE_SECONDS:
            issues.append(
                "La nota no corresponde a una creación "
                "reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal de la nota no es válida."
        )


def _verify_note_creation(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []
    persisted_note = None

    try:
        requested_title, requested_content = (
            _prepare_note_creation(arguments)
        )

        if (
            output.get("title") != requested_title
            or output.get("content")
            != requested_content
        ):
            issues.append(
                "La nota creada no coincide con la "
                "solicitud confirmada."
            )
    except ValueError as error:
        issues.append(
            "La solicitud confirmada ya no es válida: "
            f"{error}"
        )

    note_id = output.get("note_id")

    if not isinstance(note_id, str) or not note_id.strip():
        issues.append(
            "El identificador de la nota no es válido."
        )
    else:
        try:
            persisted_note = database.get_note_record(
                note_id
            )
        except sqlite3.Error:
            issues.append(
                "No fue posible consultar la nota "
                "persistida."
            )

    if persisted_note is None:
        issues.append(
            "La nota no está presente en la base de datos."
        )
    else:
        persisted_fields = (
            "note_id",
            "title",
            "content",
            "is_active",
            "created_at",
            "updated_at",
        )

        if any(
            output.get(field_name)
            != persisted_note.get(field_name)
            for field_name in persisted_fields
        ):
            issues.append(
                "El resultado no coincide con la nota "
                "persistida."
            )

    if output.get("is_active") is not True:
        issues.append(
            "La nota creada no quedó activa."
        )

    if output.get("created_at") != output.get(
        "updated_at"
    ):
        issues.append(
            "Las fechas iniciales de la nota no coinciden."
        )

    _check_recent_timestamp(
        output.get("created_at"),
        issues,
    )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "La nota persistida fue verificada."
            if passed
            else (
                "La creación de la nota no superó la "
                "verificación."
            )
        ),
        evidence={
            "note_id": note_id,
            "database_record_found": (
                persisted_note is not None
            ),
            "issues": issues,
        },
    )


async def verify_note_create(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_note_creation,
        arguments,
        output,
    )
