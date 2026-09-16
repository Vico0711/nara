import asyncio
import hashlib
import re
import stat

from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

from .file_paths import (
    AuthorizedPathResolution,
    resolve_authorized_path,
)
from .file_read_text_policy import (
    ALLOWED_TEXT_EXTENSIONS,
    MAX_RETURNED_CHARACTERS,
    MAX_TEXT_FILE_SIZE_BYTES,
)
from .runtime import VerificationResult

PROTECTED_FILE_SUFFIXES = frozenset(
    {
        ".key",
        ".pem",
        ".pfx",
        ".p12",
        ".kdbx",
    }
)

PROTECTED_FILE_NAMES = frozenset(
    {
        ".env",
        "session.token",
        "credentials.json",
        "secrets.json",
        "id_rsa",
        "id_ed25519",
    }
)

SENSITIVE_NAME_WORDS = frozenset(
    {
        "password",
        "passwords",
        "credential",
        "credentials",
        "secret",
        "secrets",
        "token",
        "tokens",
    }
)

EXPECTED_OUTPUT_FIELDS = frozenset(
    {
        "captured_at",
        "root_id",
        "root_display_name",
        "relative_path",
        "name",
        "extension",
        "encoding",
        "size_bytes",
        "modified_at",
        "content",
        "returned_characters",
        "total_characters",
        "total_lines",
        "truncated",
        "content_sha256",
        "content_is_untrusted",
    }
)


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


def _is_protected_file_name(
    name: str,
) -> bool:
    normalized_name = name.casefold()

    if normalized_name in PROTECTED_FILE_NAMES:
        return True

    if normalized_name.startswith(".env"):
        return True

    suffix = PurePosixPath(
        normalized_name
    ).suffix

    if suffix in PROTECTED_FILE_SUFFIXES:
        return True

    words = set(
        re.findall(
            r"[a-z0-9]+",
            normalized_name,
        )
    )

    if words & SENSITIVE_NAME_WORDS:
        return True

    if (
        "recovery" in words
        and (
            "code" in words
            or "codes" in words
        )
    ):
        return True

    if (
        "backup" in words
        and (
            "code" in words
            or "codes" in words
        )
    ):
        return True

    return False


def _metadata_identity(
    metadata: Any,
) -> tuple[int, int, int, int]:
    modified_ns = getattr(
        metadata,
        "st_mtime_ns",
        int(metadata.st_mtime * 1_000_000_000),
    )

    return (
        int(getattr(metadata, "st_dev", 0)),
        int(getattr(metadata, "st_ino", 0)),
        int(metadata.st_size),
        int(modified_ns),
    )


def _validate_text_target(
    arguments: dict[str, Any],
) -> tuple[
    AuthorizedPathResolution,
    Any,
    str,
]:
    resolution = resolve_authorized_path(
        arguments
    )

    try:
        metadata = (
            resolution.requested_path.lstat()
        )
    except OSError as error:
        raise RuntimeError(
            "No fue posible comprobar el archivo "
            "solicitado."
        ) from error

    if (
        stat.S_ISLNK(metadata.st_mode)
        or _is_reparse_point(metadata)
    ):
        raise PermissionError(
            "No se permite leer enlaces ni puntos "
            "de reanálisis."
        )

    if stat.S_ISDIR(metadata.st_mode):
        raise IsADirectoryError(
            "La ruta solicitada corresponde a una "
            "carpeta, no a un archivo."
        )

    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(
            "La ruta solicitada no corresponde a un "
            "archivo regular."
        )

    if _is_protected_file_name(
        resolution.requested_path.name
    ):
        raise PermissionError(
            "El archivo solicitado está protegido "
            "por las reglas de seguridad."
        )

    extension = (
        resolution.requested_path.suffix.casefold()
    )

    if extension not in ALLOWED_TEXT_EXTENSIONS:
        raise ValueError(
            "El formato del archivo no está permitido "
            "para lectura de texto."
        )

    size_bytes = int(metadata.st_size)

    if size_bytes > MAX_TEXT_FILE_SIZE_BYTES:
        raise ValueError(
            "El archivo supera el tamaño máximo "
            "permitido para lectura."
        )

    return (
        resolution,
        metadata,
        extension,
    )


def _collect_file_text(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    (
        resolution,
        metadata_before,
        extension,
    ) = _validate_text_target(arguments)

    identity_before = _metadata_identity(
        metadata_before
    )

    try:
        raw_content = (
            resolution.requested_path.read_bytes()
        )
    except OSError as error:
        raise RuntimeError(
            "No fue posible leer el archivo "
            "solicitado."
        ) from error

    try:
        metadata_after = (
            resolution.requested_path.lstat()
        )
    except OSError as error:
        raise RuntimeError(
            "No fue posible comprobar el archivo "
            "después de la lectura."
        ) from error

    if (
        stat.S_ISLNK(metadata_after.st_mode)
        or _is_reparse_point(metadata_after)
    ):
        raise PermissionError(
            "El archivo cambió a un enlace durante "
            "la lectura."
        )

    if (
        identity_before
        != _metadata_identity(metadata_after)
        or len(raw_content)
        != int(metadata_after.st_size)
    ):
        raise RuntimeError(
            "El archivo cambió durante la lectura."
        )

    has_utf8_bom = raw_content.startswith(
        b"\xef\xbb\xbf"
    )
    encoding = (
        "utf-8-sig"
        if has_utf8_bom
        else "utf-8"
    )

    try:
        decoded_content = raw_content.decode(
            encoding
        )
    except UnicodeDecodeError as error:
        raise ValueError(
            "El archivo no contiene texto UTF-8 "
            "válido."
        ) from error

    if "\x00" in decoded_content:
        raise ValueError(
            "El archivo contiene datos binarios y "
            "no puede leerse como texto."
        )

    total_characters = len(decoded_content)
    truncated = (
        total_characters
        > MAX_RETURNED_CHARACTERS
    )
    returned_content = decoded_content[
        :MAX_RETURNED_CHARACTERS
    ]

    total_lines = (
        len(decoded_content.splitlines())
        if decoded_content
        else 0
    )

    modified_at = datetime.fromtimestamp(
        metadata_after.st_mtime,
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
        "extension": extension,
        "encoding": encoding,
        "size_bytes": len(raw_content),
        "modified_at": modified_at,
        "content": returned_content,
        "returned_characters": len(
            returned_content
        ),
        "total_characters": total_characters,
        "total_lines": total_lines,
        "truncated": truncated,
        "content_sha256": hashlib.sha256(
            raw_content
        ).hexdigest(),
        "content_is_untrusted": True,
    }


async def execute_file_read_text(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_file_text,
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


def _verify_file_read_text(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    if set(output) != EXPECTED_OUTPUT_FIELDS:
        issues.append(
            "La salida no contiene exactamente los "
            "campos esperados."
        )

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
                    "La lectura no corresponde a una "
                    "captura reciente."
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

    if (
        not isinstance(relative_path, str)
        or not relative_path
        or relative_path == "."
    ):
        issues.append(
            "La ruta relativa del archivo no es válida."
        )
    else:
        parsed_path = PurePosixPath(
            relative_path
        )

        if (
            "\\" in relative_path
            or parsed_path.is_absolute()
            or ".." in parsed_path.parts
        ):
            issues.append(
                "La ruta relativa no permanece dentro "
                "de la raíz autorizada."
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

    extension = output.get("extension")

    if (
        not isinstance(extension, str)
        or extension
        not in ALLOWED_TEXT_EXTENSIONS
    ):
        issues.append(
            "La extensión informada no está permitida."
        )

    encoding = output.get("encoding")

    if encoding not in {
        "utf-8",
        "utf-8-sig",
    }:
        issues.append(
            "La codificación informada no es válida."
        )

    size_bytes = output.get("size_bytes")

    if (
        not isinstance(size_bytes, int)
        or isinstance(size_bytes, bool)
        or size_bytes < 0
        or size_bytes
        > MAX_TEXT_FILE_SIZE_BYTES
    ):
        issues.append(
            "El tamaño informado no es válido."
        )

    content = output.get("content")
    returned_characters = output.get(
        "returned_characters"
    )
    total_characters = output.get(
        "total_characters"
    )
    total_lines = output.get("total_lines")
    truncated = output.get("truncated")

    if not isinstance(content, str):
        issues.append(
            "El contenido devuelto no es texto."
        )

    if (
        not isinstance(returned_characters, int)
        or isinstance(
            returned_characters,
            bool,
        )
        or returned_characters < 0
    ):
        issues.append(
            "La cantidad de caracteres devueltos "
            "no es válida."
        )

    if (
        not isinstance(total_characters, int)
        or isinstance(total_characters, bool)
        or total_characters < 0
    ):
        issues.append(
            "La cantidad total de caracteres "
            "no es válida."
        )

    if (
        not isinstance(total_lines, int)
        or isinstance(total_lines, bool)
        or total_lines < 0
    ):
        issues.append(
            "La cantidad total de líneas no es válida."
        )

    if not isinstance(truncated, bool):
        issues.append(
            "El indicador de truncamiento no es válido."
        )

    if (
        isinstance(content, str)
        and isinstance(
            returned_characters,
            int,
        )
        and not isinstance(
            returned_characters,
            bool,
        )
        and len(content)
        != returned_characters
    ):
        issues.append(
            "La longitud del contenido no coincide."
        )

    if (
        isinstance(total_characters, int)
        and not isinstance(
            total_characters,
            bool,
        )
        and isinstance(
            returned_characters,
            int,
        )
        and not isinstance(
            returned_characters,
            bool,
        )
    ):
        expected_returned = min(
            total_characters,
            MAX_RETURNED_CHARACTERS,
        )

        if returned_characters != expected_returned:
            issues.append(
                "La cantidad de caracteres devueltos "
                "no coincide con el límite."
            )

        expected_truncated = (
            total_characters
            > MAX_RETURNED_CHARACTERS
        )

        if truncated != expected_truncated:
            issues.append(
                "El indicador de truncamiento no "
                "coincide con la longitud."
            )

    content_sha256 = output.get(
        "content_sha256"
    )

    if (
        not isinstance(content_sha256, str)
        or re.fullmatch(
            r"[0-9a-f]{64}",
            content_sha256,
        )
        is None
    ):
        issues.append(
            "La huella del contenido no es válida."
        )

    if (
        output.get("content_is_untrusted")
        is not True
    ):
        issues.append(
            "El contenido no fue marcado como "
            "información no confiable."
        )

    if not _is_valid_datetime(
        output.get("modified_at")
    ):
        issues.append(
            "La fecha de modificación no es válida."
        )

    try:
        observed = _collect_file_text(
            arguments
        )
    except Exception:
        observed = None
        issues.append(
            "No fue posible comprobar nuevamente "
            "la lectura del archivo autorizado."
        )

    if observed is not None:
        for field in (
            EXPECTED_OUTPUT_FIELDS
            - {"captured_at"}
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
            "La lectura del archivo autorizado "
            "fue verificada."
            if passed
            else
            "La lectura del archivo no superó "
            "la verificación."
        ),
        evidence={
            "root_id": output.get("root_id"),
            "relative_path": output.get(
                "relative_path"
            ),
            "observed_sha256": output.get(
                "content_sha256"
            ),
            "observed_truncated": output.get(
                "truncated"
            ),
            "issues": issues,
        },
    )


async def verify_file_read_text(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_file_read_text,
        arguments,
        output,
    )