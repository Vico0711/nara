import asyncio
import stat

from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

from .file_paths import resolve_authorized_path
from .runtime import VerificationResult


def _is_reparse_point(
    metadata: Any,
) -> bool:
    file_attributes = getattr(
        metadata,
        "st_file_attributes",
        0,
    )
    reparse_attribute = getattr(
        stat,
        "FILE_ATTRIBUTE_REPARSE_POINT",
        0,
    )

    return bool(
        reparse_attribute
        and file_attributes & reparse_attribute
    )


def _metadata_kind(
    metadata: Any,
) -> str:
    if (
        stat.S_ISLNK(metadata.st_mode)
        or _is_reparse_point(metadata)
    ):
        return "symlink"

    if stat.S_ISDIR(metadata.st_mode):
        return "directory"

    if stat.S_ISREG(metadata.st_mode):
        return "file"

    return "other"


def _collect_file_metadata(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    resolution = resolve_authorized_path(
        arguments
    )

    try:
        metadata = (
            resolution.requested_path.lstat()
        )
    except OSError as error:
        raise RuntimeError(
            "No fue posible obtener los metadatos "
            "de la ruta solicitada."
        ) from error

    kind = _metadata_kind(metadata)

    size_bytes = (
        int(metadata.st_size)
        if kind == "file"
        else None
    )

    extension = (
        resolution.requested_path.suffix
        if (
            kind == "file"
            and resolution.requested_path.suffix
        )
        else None
    )

    modified_at = datetime.fromtimestamp(
        metadata.st_mtime,
        timezone.utc,
    ).isoformat()

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "root_id": resolution.root.root_id,
        "root_display_name": (
            resolution.root.display_name
        ),
        "relative_path": (
            resolution.relative_path
        ),
        "name": resolution.requested_path.name,
        "kind": kind,
        "size_bytes": size_bytes,
        "extension": extension,
        "modified_at": modified_at,
    }


async def execute_file_metadata(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_file_metadata,
        arguments,
    )


def _is_valid_datetime(
    value: Any,
) -> bool:
    if not isinstance(value, str):
        return False

    try:
        parsed = datetime.fromisoformat(
            value.replace(
                "Z",
                "+00:00",
            )
        )
    except ValueError:
        return False

    return parsed.tzinfo is not None


def _verify_file_metadata(
    arguments: dict[str, Any],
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

        if captured_at.tzinfo is None:
            issues.append(
                "La marca temporal no incluye "
                "zona horaria."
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

            if age_seconds > 30:
                issues.append(
                    "Los metadatos no corresponden "
                    "a una captura reciente."
                )
    except (
        KeyError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal no es válida."
        )

    relative_path = output.get(
        "relative_path"
    )

    if not isinstance(relative_path, str):
        issues.append(
            "La ruta relativa no es válida."
        )
    elif relative_path != ".":
        parsed_path = PurePosixPath(
            relative_path
        )

        if (
            not relative_path
            or "\\" in relative_path
            or parsed_path.is_absolute()
            or ".." in parsed_path.parts
        ):
            issues.append(
                "La ruta relativa no permanece "
                "dentro de la raíz autorizada."
            )

    name = output.get("name")

    if (
        not isinstance(name, str)
        or not name
        or "/" in name
        or "\\" in name
        or name in {".", ".."}
    ):
        issues.append(
            "El nombre informado no es válido."
        )

    kind = output.get("kind")

    if kind not in {
        "file",
        "directory",
        "symlink",
        "other",
    }:
        issues.append(
            "El tipo informado no es válido."
        )

    size_bytes = output.get("size_bytes")

    if kind == "file":
        if (
            not isinstance(size_bytes, int)
            or isinstance(size_bytes, bool)
            or size_bytes < 0
        ):
            issues.append(
                "El tamaño informado no es válido."
            )
    elif size_bytes is not None:
        issues.append(
            "La ruta no debería informar un tamaño "
            "de archivo."
        )

    extension = output.get("extension")

    if extension is not None:
        if (
            not isinstance(extension, str)
            or not extension.startswith(".")
            or "/" in extension
            or "\\" in extension
        ):
            issues.append(
                "La extensión informada no es válida."
            )

    if kind != "file" and extension is not None:
        issues.append(
            "Solo los archivos pueden informar "
            "una extensión."
        )

    if not _is_valid_datetime(
        output.get("modified_at")
    ):
        issues.append(
            "La fecha de modificación no es válida."
        )

    try:
        observed = _collect_file_metadata(
            arguments
        )
    except Exception:
        observed = None
        issues.append(
            "No fue posible comprobar nuevamente "
            "los metadatos de la ruta autorizada."
        )

    if observed is not None:
        for field in (
            "root_id",
            "root_display_name",
            "relative_path",
            "name",
            "kind",
            "size_bytes",
            "extension",
            "modified_at",
        ):
            if output.get(field) != observed.get(
                field
            ):
                issues.append(
                    f"El campo {field} no coincide "
                    "con la comprobación actual."
                )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "Los metadatos de la ruta autorizada "
            "fueron verificados."
            if passed
            else
            "Los metadatos de la ruta no superaron "
            "la verificación."
        ),
        evidence={
            "root_id": output.get("root_id"),
            "relative_path": output.get(
                "relative_path"
            ),
            "observed_kind": output.get("kind"),
            "issues": issues,
        },
    )


async def verify_file_metadata(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_file_metadata,
        arguments,
        output,
    )