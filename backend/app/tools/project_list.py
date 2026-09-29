import asyncio

from datetime import datetime, timezone
from typing import Any

from .. import database
from .runtime import VerificationResult


MAX_PROJECT_RESULT_AGE_SECONDS = 30


def _read_active_projects(
) -> list[dict[str, Any]]:
    return database.list_project_records(
        active_only=True
    )


def _collect_project_list() -> dict[str, Any]:
    projects = _read_active_projects()

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "project_count": len(projects),
        "projects": projects,
    }


async def execute_project_list(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    if arguments:
        raise ValueError(
            "projects.list no acepta argumentos."
        )

    return await asyncio.to_thread(
        _collect_project_list
    )


def _verify_project_list(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        raw_captured_at = output["captured_at"]

        if not isinstance(raw_captured_at, str):
            raise TypeError

        captured_at = datetime.fromisoformat(
            raw_captured_at.replace(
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
                    - captured_at.astimezone(
                        timezone.utc
                    )
                ).total_seconds()
            )

            if (
                age_seconds
                > MAX_PROJECT_RESULT_AGE_SECONDS
            ):
                issues.append(
                    "El listado de proyectos no "
                    "corresponde a una captura reciente."
                )
    except (
        KeyError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal del listado "
            "no es válida."
        )

    reported_projects = output.get("projects")

    if not isinstance(reported_projects, list):
        issues.append(
            "La colección de proyectos no es válida."
        )
        reported_projects = []

    reported_count = output.get("project_count")

    if (
        isinstance(reported_count, bool)
        or not isinstance(reported_count, int)
        or reported_count < 0
    ):
        issues.append(
            "La cantidad de proyectos reportada "
            "no es válida."
        )
    elif reported_count != len(reported_projects):
        issues.append(
            "La cantidad reportada no coincide con "
            "la colección de proyectos."
        )

    observed_project_ids: set[str] = set()
    observed_locations: set[tuple[str, str]] = set()

    for project in reported_projects:
        if not isinstance(project, dict):
            issues.append(
                "El listado contiene un proyecto "
                "con estructura no válida."
            )
            continue

        project_id = project.get("project_id")
        root_id = project.get("root_id")
        relative_path = project.get(
            "relative_path"
        )

        if not isinstance(project_id, str):
            issues.append(
                "Un proyecto no posee un "
                "identificador válido."
            )
        elif project_id in observed_project_ids:
            issues.append(
                "El listado contiene un proyecto "
                "duplicado."
            )
        else:
            observed_project_ids.add(project_id)

        if (
            isinstance(root_id, str)
            and isinstance(relative_path, str)
        ):
            location = (
                root_id,
                relative_path,
            )

            if location in observed_locations:
                issues.append(
                    "El listado contiene una ubicación "
                    "de proyecto duplicada."
                )
            else:
                observed_locations.add(location)

        if project.get("is_active") is not True:
            issues.append(
                "El listado contiene un proyecto "
                "que no está activo."
            )

    observed_projects = _read_active_projects()

    if reported_projects != observed_projects:
        issues.append(
            "Los proyectos registrados cambiaron "
            "o no coinciden con la verificación."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El listado de proyectos registrados "
            "fue verificado."
            if passed
            else (
                "El listado de proyectos no superó "
                "la verificación."
            )
        ),
        evidence={
            "reported_project_count": (
                reported_count
                if isinstance(reported_count, int)
                and not isinstance(
                    reported_count,
                    bool,
                )
                else None
            ),
            "observed_project_count": len(
                observed_projects
            ),
            "issues": issues,
        },
    )


async def verify_project_list(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_project_list,
        output,
    )