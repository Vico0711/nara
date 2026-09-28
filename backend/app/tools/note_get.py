import asyncio
from datetime import datetime, timezone
from typing import Any

from .. import database
from .runtime import VerificationResult


MAX_NOTE_ID_LENGTH = 100
MAX_VERIFICATION_AGE_SECONDS = 30


def _prepare_note_id(
    arguments: dict[str, Any],
) -> str:
    if set(arguments) != {"note_id"}:
        raise ValueError(
            "La solicitud de consulta de la nota no tiene "
            "el formato permitido."
        )

    note_id = arguments.get("note_id")

    if not isinstance(note_id, str):
        raise ValueError(
            "El identificador de la nota debe ser una "
            "cadena."
        )

    normalized = note_id.strip()

    if not normalized:
        raise ValueError(
            "El identificador de la nota no puede estar "
            "vacÃ­o."
        )

    if len(normalized) > MAX_NOTE_ID_LENGTH:
        raise ValueError(
            "El identificador de la nota supera la "
            "longitud permitida."
        )

    return normalized


def _read_active_note(
    note_id: str,
) -> dict[str, Any] | None:
    return database.get_note_record(
        note_id,
        active_only=True,
    )


def _collect_note(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    note_id = _prepare_note_id(arguments)
    note = _read_active_note(note_id)

    return {
        "checked_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "note_id": note_id,
        "found": note is not None,
        "note": note,
    }


async def execute_note_get(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_note,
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
                - checked_at.astimezone(timezone.utc)
            ).total_seconds()
        )

        if age_seconds > MAX_VERIFICATION_AGE_SECONDS:
            issues.append(
                "La consulta de la nota no corresponde "
                "a una observaciÃ³n reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal de la consulta no es vÃ¡lida."
        )


def _verify_note_get(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        requested_note_id = _prepare_note_id(arguments)
    except ValueError as error:
        requested_note_id = None
        issues.append(
            "La solicitud de consulta ya no es vÃ¡lida: "
            f"{error}"
        )

    if output.get("note_id") != requested_note_id:
        issues.append(
            "El identificador reportado no coincide con "
            "la solicitud."
        )

    _check_recent_timestamp(
        output.get("checked_at"),
        issues,
    )

    reported_found = output.get("found")

    if not isinstance(reported_found, bool):
        issues.append(
            "El resultado no indica correctamente si la "
            "nota fue encontrada."
        )

    reported_note = output.get("note")

    if reported_note is not None and not isinstance(
        reported_note,
        dict,
    ):
        issues.append(
            "La nota reportada no tiene una estructura "
            "vÃ¡lida."
        )

    observed_note = (
        _read_active_note(requested_note_id)
        if requested_note_id is not None
        else None
    )
    observed_found = observed_note is not None

    if reported_found != observed_found:
        issues.append(
            "El estado de la consulta no coincide con la "
            "segunda observaciÃ³n."
        )

    if reported_note != observed_note:
        issues.append(
            "La nota reportada cambiÃ³ o no coincide con "
            "la segunda observaciÃ³n."
        )

    if (
        isinstance(reported_note, dict)
        and reported_note.get("is_active") is not True
    ):
        issues.append(
            "La consulta reportÃ³ una nota que no estÃ¡ "
            "activa."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "La consulta de la nota fue verificada."
            if passed
            else (
                "La consulta de la nota no superÃ³ la "
                "verificaciÃ³n."
            )
        ),
        evidence={
            "note_id": requested_note_id,
            "reported_found": (
                reported_found
                if isinstance(reported_found, bool)
                else None
            ),
            "observed_found": observed_found,
            "issues": issues,
        },
    )


async def verify_note_get(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_note_get,
        arguments,
        output,
    )