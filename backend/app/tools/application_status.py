import asyncio
from collections import Counter
from datetime import datetime, timezone
from typing import Any

import psutil

from ..config import AUTHORIZED_APPLICATIONS
from .runtime import VerificationResult


def _scan_process_names() -> tuple[Counter[str], int]:
    process_counts: Counter[str] = Counter()
    access_denied_count = 0

    for process in psutil.process_iter(["name"]):
        try:
            name = process.info.get("name")
        except psutil.AccessDenied:
            access_denied_count += 1
            continue
        except (
            psutil.NoSuchProcess,
            psutil.ZombieProcess,
        ):
            continue

        if not isinstance(name, str):
            continue

        normalized_name = name.strip().casefold()

        if normalized_name:
            process_counts[normalized_name] += 1

    return process_counts, access_denied_count


def _build_application_rows(
    process_counts: Counter[str],
) -> list[dict[str, Any]]:
    applications: list[dict[str, Any]] = []

    for application in AUTHORIZED_APPLICATIONS:
        process_count = sum(
            process_counts[process_name.casefold()]
            for process_name in application.process_names
        )

        applications.append(
            {
                "application_id": (
                    application.application_id
                ),
                "display_name": application.display_name,
                "running": process_count > 0,
                "process_count": process_count,
            }
        )

    return applications


def _collect_application_status() -> dict[str, Any]:
    process_counts, access_denied_count = (
        _scan_process_names()
    )

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "applications": _build_application_rows(
            process_counts
        ),
        "access_denied_count": access_denied_count,
    }


async def execute_application_status(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    return await asyncio.to_thread(
        _collect_application_status
    )


def _verify_application_status(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        captured_at = datetime.fromisoformat(
            output["captured_at"].replace(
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
            age_seconds = abs(
                (
                    datetime.now(timezone.utc)
                    - captured_at.astimezone(timezone.utc)
                ).total_seconds()
            )

            if age_seconds > 30:
                issues.append(
                    "La consulta no corresponde a una "
                    "captura reciente."
                )
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal no es válida."
        )

    configured_by_id = {
        application.application_id: application
        for application in AUTHORIZED_APPLICATIONS
    }
    reported_rows = output["applications"]
    reported_by_id: dict[str, dict[str, Any]] = {}

    for row in reported_rows:
        application_id = row["application_id"]

        if application_id in reported_by_id:
            issues.append(
                "El resultado contiene una aplicación "
                "duplicada."
            )
            continue

        reported_by_id[application_id] = row

        configured = configured_by_id.get(
            application_id
        )

        if configured is None:
            issues.append(
                "El resultado contiene una aplicación "
                "no autorizada."
            )
            continue

        if row["display_name"] != configured.display_name:
            issues.append(
                "El nombre visible de una aplicación "
                "no coincide con el catálogo autorizado."
            )

        expected_running = row["process_count"] > 0

        if row["running"] != expected_running:
            issues.append(
                "El estado de ejecución no coincide con "
                "la cantidad de procesos detectados."
            )

    configured_ids = set(configured_by_id)
    reported_ids = set(reported_by_id)

    if reported_ids != configured_ids:
        issues.append(
            "El resultado no contiene exactamente el "
            "catálogo de aplicaciones autorizadas."
        )

    observed_counts, observed_access_denied = (
        _scan_process_names()
    )
    observed_rows = _build_application_rows(
        observed_counts
    )
    observed_by_id = {
        row["application_id"]: row
        for row in observed_rows
    }

    for application_id in configured_ids:
        reported = reported_by_id.get(application_id)
        observed = observed_by_id[application_id]

        if reported is None:
            continue

        if (
            reported["process_count"]
            != observed["process_count"]
        ):
            issues.append(
                "La cantidad de procesos cambió o no "
                "coincide con la verificación."
            )

        if reported["running"] != observed["running"]:
            issues.append(
                "El estado de una aplicación cambió o no "
                "coincide con la verificación."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El estado de las aplicaciones autorizadas "
            "fue verificado."
            if passed
            else (
                "El estado de las aplicaciones no superó "
                "la verificación."
            )
        ),
        evidence={
            "authorized_application_count": len(
                AUTHORIZED_APPLICATIONS
            ),
            "observed_process_counts": {
                application_id: row["process_count"]
                for application_id, row
                in observed_by_id.items()
            },
            "observed_access_denied_count": (
                observed_access_denied
            ),
            "issues": issues,
        },
    )


async def verify_application_status(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_application_status,
        output,
    )