import asyncio
from datetime import datetime, timezone
from typing import Any

from .. import database
from .runtime import VerificationResult


DEFAULT_NOTE_LIST_LIMIT = 20
MAX_NOTE_LIST_LIMIT = 50
MAX_NOTE_PREVIEW_LENGTH = 200
MAX_VERIFICATION_AGE_SECONDS = 30


def _prepare_limit(
    arguments: dict[str, Any],
) -> int:
    if not set(arguments).issubset({"limit"}):
        raise ValueError(
            "La solicitud del listado de notas no tiene "
            "el formato permitido."
        )

    limit = arguments.get(
        "limit",
        DEFAULT_NOTE_LIST_LIMIT,
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_NOTE_LIST_LIMIT
    ):
        raise ValueError(
            "El lÃ­mite de notas debe ser un entero "
            "entre 1 y 50."
        )

    return limit


def _build_content_preview(content: str) -> str:
    if len(content) <= MAX_NOTE_PREVIEW_LENGTH:
        return content

    return (
        content[: MAX_NOTE_PREVIEW_LENGTH - 3]
        + "..."
    )


def _build_note_summary(
    note: dict[str, Any],
) -> dict[str, Any]:
    return {
        "note_id": note["note_id"],
        "title": note["title"],
        "content_preview": _build_content_preview(
            note["content"]
        ),
        "is_active": note["is_active"],
        "created_at": note["created_at"],
        "updated_at": note["updated_at"],
    }


def _read_active_notes(
    limit: int,
) -> list[dict[str, Any]]:
    notes = database.list_note_records(
        active_only=True,
        limit=limit,
    )

    return [
        _build_note_summary(note)
        for note in notes
    ]


def _collect_note_list(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    limit = _prepare_limit(arguments)
    notes = _read_active_notes(limit)

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "limit": limit,
        "note_count": len(notes),
        "notes": notes,
    }


async def execute_note_list(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_note_list,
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
                - captured_at.astimezone(timezone.utc)
            ).total_seconds()
        )

        if age_seconds > MAX_VERIFICATION_AGE_SECONDS:
            issues.append(
                "El listado de notas no corresponde a "
                "una captura reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal del listado no es vÃ¡lida."
        )


def _verify_note_list(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        requested_limit = _prepare_limit(arguments)
    except ValueError as error:
        requested_limit = None
        issues.append(
            "La solicitud del listado ya no es vÃ¡lida: "
            f"{error}"
        )

    reported_limit = output.get("limit")

    if reported_limit != requested_limit:
        issues.append(
            "El lÃ­mite reportado no coincide con la "
            "solicitud."
        )

    _check_recent_timestamp(
        output.get("captured_at"),
        issues,
    )

    reported_notes = output.get("notes")

    if not isinstance(reported_notes, list):
        issues.append(
            "La colecciÃ³n de notas no es vÃ¡lida."
        )
        reported_notes = []

    reported_count = output.get("note_count")

    if (
        isinstance(reported_count, bool)
        or not isinstance(reported_count, int)
        or reported_count < 0
    ):
        issues.append(
            "La cantidad de notas reportada no es vÃ¡lida."
        )
    elif reported_count != len(reported_notes):
        issues.append(
            "La cantidad reportada no coincide con la "
            "colecciÃ³n de notas."
        )

    observed_note_ids: set[str] = set()

    for note in reported_notes:
        if not isinstance(note, dict):
            issues.append(
                "El listado contiene una nota con "
                "estructura no vÃ¡lida."
            )
            continue

        note_id = note.get("note_id")

        if not isinstance(note_id, str) or not note_id:
            issues.append(
                "Una nota no posee un identificador "
                "vÃ¡lido."
            )
        elif note_id in observed_note_ids:
            issues.append(
                "El listado contiene una nota duplicada."
            )
        else:
            observed_note_ids.add(note_id)

        if note.get("is_active") is not True:
            issues.append(
                "El listado contiene una nota que no "
                "estÃ¡ activa."
            )

        preview = note.get("content_preview")

        if (
            not isinstance(preview, str)
            or len(preview) > MAX_NOTE_PREVIEW_LENGTH
        ):
            issues.append(
                "Una nota posee una vista previa no vÃ¡lida."
            )

    observed_notes = (
        _read_active_notes(requested_limit)
        if requested_limit is not None
        else []
    )

    if reported_notes != observed_notes:
        issues.append(
            "Las notas guardadas cambiaron o no coinciden "
            "con la verificaciÃ³n."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El listado de notas fue verificado."
            if passed
            else (
                "El listado de notas no superÃ³ la "
                "verificaciÃ³n."
            )
        ),
        evidence={
            "reported_note_count": (
                reported_count
                if isinstance(reported_count, int)
                and not isinstance(reported_count, bool)
                else None
            ),
            "observed_note_count": len(observed_notes),
            "limit": requested_limit,
            "issues": issues,
        },
    )


async def verify_note_list(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_note_list,
        arguments,
        output,
    )