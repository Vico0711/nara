import asyncio
import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from ..config import (
    AUTHORIZED_FILE_ROOTS,
    AuthorizedFileRoot,
)
from .runtime import VerificationResult


MAX_RELATIVE_PATH_LENGTH = 512
MAX_DIRECTORY_ENTRIES = 200

WINDOWS_DRIVE_PATTERN = re.compile(
    r"^[A-Za-z]:"
)

INVALID_WINDOWS_PATH_CHARACTERS = {
    "<",
    ">",
    ":",
    '"',
    "|",
    "?",
    "*",
}


def _authorized_roots_by_id(
) -> dict[str, AuthorizedFileRoot]:
    return {
        root.root_id: root
        for root in AUTHORIZED_FILE_ROOTS
    }


def _get_authorized_root(
    root_id: str,
) -> AuthorizedFileRoot:
    root = _authorized_roots_by_id().get(
        root_id
    )

    if root is None:
        raise ValueError(
            "La raíz solicitada no está autorizada."
        )

    return root


def _normalize_relative_path(
    value: str,
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            "relative_path debe ser una cadena."
        )

    candidate = value.strip()

    if not candidate:
        return "."

    if len(candidate) > MAX_RELATIVE_PATH_LENGTH:
        raise ValueError(
            "La ruta relativa supera la longitud permitida."
        )

    if any(
        ord(character) < 32
        for character in candidate
    ):
        raise ValueError(
            "La ruta contiene caracteres de control."
        )

    candidate = candidate.replace("\\", "/")

    if (
        candidate.startswith("/")
        or WINDOWS_DRIVE_PATTERN.match(candidate)
    ):
        raise PermissionError(
            "Solo se permiten rutas relativas dentro "
            "de la raíz autorizada."
        )

    if any(
        character in INVALID_WINDOWS_PATH_CHARACTERS
        for character in candidate
    ):
        raise ValueError(
            "La ruta contiene caracteres no permitidos."
        )

    path = PurePosixPath(candidate)

    if any(
        part == ".."
        for part in path.parts
    ):
        raise PermissionError(
            "La ruta intenta salir de la raíz autorizada."
        )

    normalized_parts = [
        part
        for part in path.parts
        if part not in {"", "."}
    ]

    if not normalized_parts:
        return "."

    return "/".join(normalized_parts)


def _resolve_authorized_directory(
    arguments: dict[str, Any],
) -> tuple[
    AuthorizedFileRoot,
    str,
    Path,
]:
    if set(arguments) != {
        "root_id",
        "relative_path",
    }:
        raise ValueError(
            "La herramienta requiere únicamente root_id "
            "y relative_path."
        )

    root_id = arguments.get("root_id")
    relative_path = arguments.get(
        "relative_path"
    )

    if not isinstance(root_id, str):
        raise ValueError(
            "root_id debe ser una cadena."
        )

    root = _get_authorized_root(root_id)
    normalized_path = _normalize_relative_path(
        relative_path
    )

    try:
        root_path = root.path.resolve(strict=True)
    except OSError as error:
        raise RuntimeError(
            "La raíz autorizada no está disponible."
        ) from error

    if not root_path.is_dir():
        raise NotADirectoryError(
            "La raíz autorizada no es una carpeta."
        )

    relative_parts = (
        ()
        if normalized_path == "."
        else tuple(normalized_path.split("/"))
    )

    try:
        resolved_path = root_path.joinpath(
            *relative_parts
        ).resolve(strict=True)
    except FileNotFoundError as error:
        raise FileNotFoundError(
            "La carpeta solicitada no existe."
        ) from error
    except OSError as error:
        raise RuntimeError(
            "No fue posible resolver la carpeta solicitada."
        ) from error

    if (
        resolved_path != root_path
        and root_path not in resolved_path.parents
    ):
        raise PermissionError(
            "La ruta resuelta está fuera de la raíz "
            "autorizada."
        )

    if not resolved_path.is_dir():
        raise NotADirectoryError(
            "La ruta solicitada no corresponde a una "
            "carpeta."
        )

    return root, normalized_path, resolved_path


def _entry_kind(path: Path) -> str:
    if path.is_symlink():
        return "symlink"

    if path.is_dir():
        return "directory"

    if path.is_file():
        return "file"

    return "other"


def _build_entry(
    path: Path,
) -> dict[str, Any]:
    kind = _entry_kind(path)
    metadata = path.lstat()

    size_bytes = (
        int(metadata.st_size)
        if kind == "file"
        else None
    )
    modified_at = datetime.fromtimestamp(
        metadata.st_mtime,
        timezone.utc,
    ).isoformat()

    return {
        "name": path.name,
        "kind": kind,
        "size_bytes": size_bytes,
        "modified_at": modified_at,
    }


def _collect_directory_listing(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    root, relative_path, directory = (
        _resolve_authorized_directory(arguments)
    )

    try:
        children = sorted(
            directory.iterdir(),
            key=lambda path: (
                path.name.casefold(),
                path.name,
            ),
        )
    except OSError as error:
        raise RuntimeError(
            "No fue posible consultar la carpeta."
        ) from error

    entry_count = len(children)
    selected_children = children[
        :MAX_DIRECTORY_ENTRIES
    ]

    entries: list[dict[str, Any]] = []
    metadata_error_count = 0

    for child in selected_children:
        try:
            entries.append(
                _build_entry(child)
            )
        except OSError:
            metadata_error_count += 1

    returned_count = len(entries)

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "root_id": root.root_id,
        "root_display_name": root.display_name,
        "relative_path": relative_path,
        "entry_count": entry_count,
        "returned_count": returned_count,
        "truncated": (
            entry_count > MAX_DIRECTORY_ENTRIES
        ),
        "metadata_error_count": (
            metadata_error_count
        ),
        "entries": entries,
    }


async def execute_file_list_directory(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_directory_listing,
        arguments,
    )


def _verify_directory_listing(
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

            if age_seconds > 30:
                issues.append(
                    "El listado no corresponde a una "
                    "captura reciente."
                )
    except (KeyError, TypeError, ValueError):
        issues.append(
            "La marca temporal no es válida."
        )

    try:
        observed = _collect_directory_listing(
            arguments
        )
    except Exception:
        observed = None
        issues.append(
            "No fue posible comprobar nuevamente la "
            "carpeta autorizada."
        )

    entries = output.get("entries")

    if not isinstance(entries, list):
        issues.append(
            "La lista de elementos no es válida."
        )
        entries = []

    reported_names: list[str] = []

    for entry in entries:
        if not isinstance(entry, dict):
            issues.append(
                "El listado contiene un elemento inválido."
            )
            continue

        name = entry.get("name")

        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or "\\" in name
            or name in {".", ".."}
        ):
            issues.append(
                "El listado contiene un nombre no válido."
            )
            continue

        reported_names.append(name)

        if entry.get("kind") not in {
            "file",
            "directory",
            "symlink",
            "other",
        }:
            issues.append(
                f"El tipo informado para {name} no es válido."
            )

        size_bytes = entry.get("size_bytes")

        if not (
            size_bytes is None
            or (
                isinstance(size_bytes, int)
                and not isinstance(size_bytes, bool)
                and size_bytes >= 0
            )
        ):
            issues.append(
                f"El tamaño informado para {name} no es válido."
            )

        modified_at = entry.get("modified_at")

        if not isinstance(modified_at, str):
            issues.append(
                f"La fecha informada para {name} no es válida."
            )

    expected_order = sorted(
        reported_names,
        key=lambda name: (
            name.casefold(),
            name,
        ),
    )

    if reported_names != expected_order:
        issues.append(
            "Los elementos no están ordenados "
            "determinísticamente."
        )

    if len(reported_names) != len(
        set(reported_names)
    ):
        issues.append(
            "El listado contiene nombres duplicados."
        )

    returned_count = output.get(
        "returned_count"
    )

    if (
        not isinstance(returned_count, int)
        or isinstance(returned_count, bool)
        or returned_count != len(entries)
    ):
        issues.append(
            "La cantidad de elementos devueltos no coincide."
        )

    if len(entries) > MAX_DIRECTORY_ENTRIES:
        issues.append(
            "El listado supera el límite de elementos."
        )

    if observed is not None:
        for field in (
            "root_id",
            "root_display_name",
            "relative_path",
            "entry_count",
            "returned_count",
            "truncated",
            "metadata_error_count",
        ):
            if output.get(field) != observed.get(field):
                issues.append(
                    f"El campo {field} no coincide con "
                    "la comprobación actual."
                )

        if entries != observed["entries"]:
            issues.append(
                "Los elementos listados no coinciden con "
                "la carpeta autorizada."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El listado de la carpeta autorizada fue "
            "verificado."
            if passed
            else
            "El listado de la carpeta no superó la "
            "verificación."
        ),
        evidence={
            "root_id": output.get("root_id"),
            "relative_path": output.get(
                "relative_path"
            ),
            "reported_entry_count": output.get(
                "entry_count"
            ),
            "issues": issues,
        },
    )


async def verify_file_list_directory(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_directory_listing,
        arguments,
        output,
    )