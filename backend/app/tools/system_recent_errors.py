import asyncio
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from ..database import get_recent_audit_failures
from .contracts import TOOL_NAME_PATTERN
from .runtime import VerificationResult


RECENT_WINDOW_HOURS = 24
RECENT_FAILURE_LIMIT = 20

SOURCE_DISPLAY_NAMES = {
    "nara-core": "Núcleo local",
    "nara-watchdog": "Supervisor independiente",
    "tool_runtime": "Ejecución de herramientas",
    "tool_supervisor": "Supervisor de herramientas",
    "permission_engine": "Sistema de permisos",
}


def _safe_tool_name(
    details: Mapping[str, Any],
) -> str | None:
    value = details.get("tool_name")

    if not isinstance(value, str):
        return None

    if re.fullmatch(TOOL_NAME_PATTERN, value) is None:
        return None

    return value


def _present_failure(
    event: dict[str, Any],
) -> dict[str, Any]:
    event_type = str(event["event_type"])
    source = str(event["source"])
    details_value = event.get("details")

    details: Mapping[str, Any] = (
        details_value
        if isinstance(details_value, Mapping)
        else {}
    )

    tool_name: str | None = None

    if event_type == "watchdog.core_unavailable":
        category = "core_unavailable"
        component = "Supervisor independiente"
        summary = (
            "El supervisor detectó que el núcleo local "
            "no estaba disponible."
        )
    elif event_type == "tool.runtime_completed":
        category = "tool_execution"
        component = "Ejecución de herramientas"
        tool_name = _safe_tool_name(details)

        summary = (
            f"La herramienta {tool_name} terminó con un fallo."
            if tool_name is not None
            else "Una herramienta terminó con un fallo."
        )
    else:
        category = "internal"
        component = SOURCE_DISPLAY_NAMES.get(
            source,
            "NARA",
        )
        summary = (
            "NARA registró un fallo interno en este componente."
        )

    return {
        "audit_event_id": int(event["id"]),
        "category": category,
        "component": component,
        "summary": summary,
        "tool_name": tool_name,
        "occurred_at": str(event["created_at"]),
    }


def _collect_recent_errors() -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc)
    since = captured_at - timedelta(
        hours=RECENT_WINDOW_HOURS
    )

    failure_count, raw_events = (
        get_recent_audit_failures(
            since,
            limit=RECENT_FAILURE_LIMIT,
        )
    )

    events = [
        _present_failure(event)
        for event in raw_events
    ]

    return {
        "captured_at": captured_at.isoformat(),
        "window_hours": RECENT_WINDOW_HOURS,
        "failure_count": failure_count,
        "returned_count": len(events),
        "truncated": failure_count > len(events),
        "events": events,
    }


async def execute_system_recent_errors(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    return await asyncio.to_thread(
        _collect_recent_errors
    )


def _verify_recent_errors(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        captured_at = datetime.fromisoformat(
            str(output["captured_at"]).replace(
                "Z",
                "+00:00",
            )
        )

        if (
            captured_at.tzinfo is None
            or captured_at.utcoffset() is None
        ):
            issues.append(
                "La marca temporal no incluye zona horaria."
            )
        else:
            captured_at = captured_at.astimezone(
                timezone.utc
            )
            age_seconds = abs(
                (
                    datetime.now(timezone.utc)
                    - captured_at
                ).total_seconds()
            )

            if age_seconds > 30:
                issues.append(
                    "La consulta de errores no es reciente."
                )
    except (KeyError, TypeError, ValueError):
        captured_at = None
        issues.append(
            "La marca temporal de la consulta no es válida."
        )

    if (
        output.get("window_hours")
        != RECENT_WINDOW_HOURS
    ):
        issues.append(
            "La ventana temporal informada no es válida."
        )

    events = output.get("events")
    failure_count = output.get("failure_count")
    returned_count = output.get("returned_count")

    if not isinstance(events, list):
        issues.append(
            "La lista de fallos recientes no es válida."
        )
        events = []

    if (
        not isinstance(failure_count, int)
        or isinstance(failure_count, bool)
        or failure_count < 0
    ):
        issues.append(
            "La cantidad total de fallos no es válida."
        )

    if returned_count != len(events):
        issues.append(
            "La cantidad de eventos devueltos no coincide."
        )

    expected_truncated = (
        isinstance(failure_count, int)
        and not isinstance(failure_count, bool)
        and failure_count > len(events)
    )

    if output.get("truncated") != expected_truncated:
        issues.append(
            "El indicador de resultados truncados no coincide."
        )

    if captured_at is not None:
        since = captured_at - timedelta(
            hours=RECENT_WINDOW_HOURS
        )

        try:
            observed_total, observed_raw_events = (
                get_recent_audit_failures(
                    since,
                    limit=RECENT_FAILURE_LIMIT,
                )
            )

            observed_events = [
                _present_failure(event)
                for event in observed_raw_events
            ]

            if failure_count != observed_total:
                issues.append(
                    "La cantidad de fallos no coincide "
                    "con la auditoría."
                )

            if events != observed_events:
                issues.append(
                    "Los eventos informados no coinciden "
                    "con la auditoría."
                )
        except Exception:
            issues.append(
                "No fue posible volver a consultar "
                "la auditoría."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "Los fallos internos recientes fueron verificados."
            if passed
            else (
                "La consulta de fallos internos no superó "
                "la verificación."
            )
        ),
        evidence={
            "window_hours": RECENT_WINDOW_HOURS,
            "reported_failure_count": (
                failure_count
                if isinstance(failure_count, int)
                else None
            ),
            "issues": issues,
        },
    )


async def verify_system_recent_errors(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_recent_errors,
        output,
    )