import asyncio
import sqlite3

from datetime import datetime, timezone
from typing import Any

from .. import database
from .file_paths import (
    AuthorizedPathResolution,
    ensure_no_reparse_points,
    resolve_authorized_path,
)
from .runtime import VerificationResult


MAX_PROJECT_NAME_LENGTH = 120
MAX_PROJECT_DESCRIPTION_LENGTH = 1_000
MAX_VERIFICATION_AGE_SECONDS = 30


def _normalize_project_name(
    value: Any,
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            "El nombre del proyecto debe ser una cadena."
        )

    normalized = value.strip()

    if not normalized:
        raise ValueError(
            "El nombre del proyecto no puede estar vacío."
        )

    if len(normalized) > MAX_PROJECT_NAME_LENGTH:
        raise ValueError(
            "El nombre del proyecto supera la longitud "
            "permitida."
        )

    return normalized


def _normalize_project_description(
    value: Any,
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(
            "La descripción del proyecto debe ser una "
            "cadena o null."
        )

    normalized = value.strip()

    if not normalized:
        return None

    if len(normalized) > MAX_PROJECT_DESCRIPTION_LENGTH:
        raise ValueError(
            "La descripción del proyecto supera la "
            "longitud permitida."
        )

    return normalized


def _prepare_registration(
    arguments: dict[str, Any],
) -> tuple[
    str,
    str | None,
    AuthorizedPathResolution,
]:
    allowed_arguments = {
        "name",
        "root_id",
        "relative_path",
        "description",
    }
    required_arguments = {
        "name",
        "root_id",
        "relative_path",
    }

    if (
        not required_arguments.issubset(arguments)
        or not set(arguments).issubset(
            allowed_arguments
        )
    ):
        raise ValueError(
            "La solicitud de registro del proyecto no "
            "tiene el formato permitido."
        )

    name = _normalize_project_name(
        arguments.get("name")
    )
    description = _normalize_project_description(
        arguments.get("description")
    )

    resolution = resolve_authorized_path(
        {
            "root_id": arguments.get("root_id"),
            "relative_path": arguments.get(
                "relative_path"
            ),
        }
    )

    if resolution.relative_path == ".":
        raise ValueError(
            "No se puede registrar la raíz autorizada "
            "completa como proyecto."
        )

    ensure_no_reparse_points(resolution)

    if not resolution.resolved_path.is_dir():
        raise NotADirectoryError(
            "La ruta del proyecto no corresponde a una "
            "carpeta."
        )

    return name, description, resolution


def _find_project_by_path(
    *,
    root_id: str,
    relative_path: str,
) -> dict[str, Any] | None:
    projects = database.list_project_records(
        active_only=False,
    )

    for project in projects:
        if (
            project["root_id"] == root_id
            and project["relative_path"]
            == relative_path
        ):
            return project

    return None


def _project_matches_request(
    project: dict[str, Any],
    *,
    name: str,
    root_id: str,
    relative_path: str,
    description: str | None,
) -> bool:
    return (
        project.get("name") == name
        and project.get("root_id") == root_id
        and project.get("relative_path")
        == relative_path
        and project.get("description") == description
        and project.get("is_active") is True
    )


def _build_registration_output(
    project: dict[str, Any],
    resolution: AuthorizedPathResolution,
    *,
    already_registered: bool,
) -> dict[str, Any]:
    return {
        "registered_at": project["created_at"],
        "checked_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "already_registered": already_registered,
        "project_id": project["project_id"],
        "name": project["name"],
        "root_id": project["root_id"],
        "root_display_name": (
            resolution.root.display_name
        ),
        "relative_path": project["relative_path"],
        "description": project["description"],
        "is_active": project["is_active"],
        "created_at": project["created_at"],
        "updated_at": project["updated_at"],
        "path_verified": True,
    }


def _register_project(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    (
        name,
        description,
        resolution,
    ) = _prepare_registration(arguments)

    root_id = resolution.root.root_id
    relative_path = resolution.relative_path

    existing_project = _find_project_by_path(
        root_id=root_id,
        relative_path=relative_path,
    )

    if existing_project is not None:
        if not _project_matches_request(
            existing_project,
            name=name,
            root_id=root_id,
            relative_path=relative_path,
            description=description,
        ):
            raise ValueError(
                "Ya existe un proyecto registrado para "
                "esa ruta, pero sus datos no coinciden "
                "con la solicitud."
            )

        return _build_registration_output(
            existing_project,
            resolution,
            already_registered=True,
        )

    try:
        project = database.create_project_record(
            name=name,
            root_id=root_id,
            relative_path=relative_path,
            description=description,
        )
    except ValueError as error:
        existing_project = _find_project_by_path(
            root_id=root_id,
            relative_path=relative_path,
        )

        if (
            existing_project is not None
            and _project_matches_request(
                existing_project,
                name=name,
                root_id=root_id,
                relative_path=relative_path,
                description=description,
            )
        ):
            return _build_registration_output(
                existing_project,
                resolution,
                already_registered=True,
            )

        raise error

    return _build_registration_output(
        project,
        resolution,
        already_registered=False,
    )


async def execute_project_register(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _register_project,
        arguments,
    )


def _check_recent_timestamp(
    value: Any,
    issues: list[str],
) -> None:
    try:
        if not isinstance(value, str):
            raise TypeError

        registered_at = datetime.fromisoformat(
            value.replace(
                "Z",
                "+00:00",
            )
        )

        if (
            registered_at.tzinfo is None
            or registered_at.utcoffset() is None
        ):
            raise ValueError

        age_seconds = abs(
            (
                datetime.now(timezone.utc)
                - registered_at.astimezone(
                    timezone.utc
                )
            ).total_seconds()
        )

        if (
            age_seconds
            > MAX_VERIFICATION_AGE_SECONDS
        ):
            issues.append(
                "El registro no corresponde a una "
                "operación reciente."
            )
    except (
        AttributeError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal del registro no es válida."
        )


def _verify_project_registration(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []
    directory_available = False
    project = None

    already_registered = output.get(
        "already_registered"
    )

    if not isinstance(already_registered, bool):
        issues.append(
            "El resultado no indica correctamente si "
            "el proyecto ya estaba registrado."
        )

    try:
        (
            requested_name,
            requested_description,
            resolution,
        ) = _prepare_registration(arguments)

        directory_available = True

        expected_request_values = {
            "name": requested_name,
            "root_id": resolution.root.root_id,
            "root_display_name": (
                resolution.root.display_name
            ),
            "relative_path": (
                resolution.relative_path
            ),
            "description": requested_description,
        }

        for field_name, expected_value in (
            expected_request_values.items()
        ):
            if output.get(field_name) != expected_value:
                issues.append(
                    "El resultado no coincide con la "
                    "solicitud confirmada."
                )
                break

    except (
        OSError,
        RuntimeError,
        ValueError,
    ) as error:
        issues.append(
            "La carpeta registrada ya no puede "
            f"verificarse: {error}"
        )

    project_id = output.get("project_id")

    if (
        not isinstance(project_id, str)
        or not project_id.strip()
    ):
        issues.append(
            "El identificador del proyecto no es válido."
        )
    else:
        try:
            project = database.get_project_record(
                project_id
            )
        except sqlite3.Error:
            issues.append(
                "No fue posible consultar el registro "
                "persistido del proyecto."
            )

    if project is None:
        issues.append(
            "El proyecto no está presente en la base "
            "de datos."
        )
    else:
        persisted_fields = (
            "project_id",
            "name",
            "root_id",
            "relative_path",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        )

        if any(
            output.get(field_name)
            != project.get(field_name)
            for field_name in persisted_fields
        ):
            issues.append(
                "El resultado no coincide con el "
                "registro persistido."
            )

    if output.get("is_active") is not True:
        issues.append(
            "El proyecto registrado no quedó activo."
        )

    if output.get("path_verified") is not True:
        issues.append(
            "El resultado no acredita la carpeta del "
            "proyecto."
        )

    if (
        output.get("registered_at")
        != output.get("created_at")
    ):
        issues.append(
            "La fecha del registro no coincide con la "
            "fecha de creación."
        )

    _check_recent_timestamp(
        output.get("checked_at"),
        issues,
    )

    if already_registered is False:
        _check_recent_timestamp(
            output.get("registered_at"),
            issues,
        )

    passed = not issues

    if passed:
        summary = (
            "El proyecto ya registrado y su carpeta "
            "autorizada fueron verificados."
            if already_registered
            else (
                "El proyecto y su carpeta autorizada "
                "fueron verificados."
            )
        )
    else:
        summary = (
            "El registro del proyecto no superó la "
            "verificación."
        )

    return VerificationResult(
        passed=passed,
        summary=summary,
        evidence={
            "project_id": project_id,
            "already_registered": (
                already_registered
                if isinstance(
                    already_registered,
                    bool,
                )
                else None
            ),
            "database_record_found": (
                project is not None
            ),
            "directory_available": (
                directory_available
            ),
            "issues": issues,
        },
    )


async def verify_project_register(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_project_registration,
        arguments,
        output,
    )