import re
import stat

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


from ..config import (
    AUTHORIZED_FILE_ROOTS,
    AuthorizedFileRoot,
)


MAX_RELATIVE_PATH_LENGTH = 512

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


@dataclass(frozen=True)
class AuthorizedPathResolution:
    root: AuthorizedFileRoot
    relative_path: str
    root_path: Path
    requested_path: Path
    resolved_path: Path


def authorized_roots_by_id(
) -> dict[str, AuthorizedFileRoot]:
    return {
        root.root_id: root
        for root in AUTHORIZED_FILE_ROOTS
    }


def get_authorized_root(
    root_id: str,
) -> AuthorizedFileRoot:
    root = authorized_roots_by_id().get(
        root_id
    )

    if root is None:
        raise ValueError(
            "La raíz solicitada no está autorizada."
        )

    return root


def normalize_relative_path(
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
            "La ruta relativa supera la longitud "
            "permitida."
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
        character
        in INVALID_WINDOWS_PATH_CHARACTERS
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


def is_within_root(
    root_path: Path,
    candidate: Path,
) -> bool:
    return (
        candidate == root_path
        or root_path in candidate.parents
    )

def is_reparse_point(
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


def ensure_no_reparse_points(
    resolution: AuthorizedPathResolution,
) -> None:
    if resolution.relative_path == ".":
        return

    current_path = resolution.root_path

    for part in resolution.relative_path.split("/"):
        current_path = current_path / part

        try:
            metadata = current_path.lstat()
        except OSError as error:
            raise RuntimeError(
                "No fue posible comprobar de forma "
                "segura la ruta solicitada."
            ) from error

        if (
            stat.S_ISLNK(metadata.st_mode)
            or is_reparse_point(metadata)
        ):
            raise PermissionError(
                "La ruta solicitada contiene enlaces "
                "simbólicos o puntos de reanálisis."
            )

def resolve_authorized_path(
    arguments: dict[str, Any],
) -> AuthorizedPathResolution:
    if set(arguments) != {
        "root_id",
        "relative_path",
    }:
        raise ValueError(
            "La herramienta requiere únicamente "
            "root_id y relative_path."
        )

    root_id = arguments.get("root_id")
    relative_path = arguments.get(
        "relative_path"
    )

    if not isinstance(root_id, str):
        raise ValueError(
            "root_id debe ser una cadena."
        )

    root = get_authorized_root(root_id)

    normalized_path = normalize_relative_path(
        relative_path
    )

    try:
        root_path = root.path.resolve(
            strict=True
        )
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
        else tuple(
            normalized_path.split("/")
        )
    )

    requested_path = root_path.joinpath(
        *relative_parts
    )

    try:
        resolved_path = requested_path.resolve(
            strict=True
        )
    except FileNotFoundError as error:
        raise FileNotFoundError(
            "La ruta solicitada no existe."
        ) from error
    except OSError as error:
        raise RuntimeError(
            "No fue posible resolver la ruta "
            "solicitada."
        ) from error

    if not is_within_root(
        root_path,
        resolved_path,
    ):
        raise PermissionError(
            "La ruta resuelta está fuera de la raíz "
            "autorizada."
        )

    return AuthorizedPathResolution(
        root=root,
        relative_path=normalized_path,
        root_path=root_path,
        requested_path=requested_path,
        resolved_path=resolved_path,
    )


def resolve_authorized_directory(
    arguments: dict[str, Any],
) -> tuple[
    AuthorizedFileRoot,
    str,
    Path,
]:
    try:
        resolution = resolve_authorized_path(
            arguments
        )
    except FileNotFoundError as error:
        raise FileNotFoundError(
            "La carpeta solicitada no existe."
        ) from error

    if not resolution.resolved_path.is_dir():
        raise NotADirectoryError(
            "La ruta solicitada no corresponde a "
            "una carpeta."
        )

    return (
        resolution.root,
        resolution.relative_path,
        resolution.resolved_path,
    )