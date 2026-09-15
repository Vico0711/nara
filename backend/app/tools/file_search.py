import asyncio
import stat
import unicodedata

from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from .file_list_directory import (
    _resolve_authorized_directory,
)
from .runtime import VerificationResult


MAX_SEARCH_QUERY_LENGTH = 128
MAX_SEARCH_RESULTS = 100
MAX_VISITED_ENTRIES = 5000

EXCLUDED_DIRECTORY_NAMES = frozenset(
    {
        ".git",
        ".pytest_cache",
        ".venv",
        "__pycache__",
        "dist",
        "node_modules",
        "target",
    }
)


def _normalize_search_text(value: str) -> str:
    normalized = unicodedata.normalize(
        "NFKD",
        value.casefold(),
    )

    return "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )


def _validate_search_arguments(
    arguments: dict[str, Any],
) -> tuple[str, str]:
    if set(arguments) != {
        "root_id",
        "query",
    }:
        raise ValueError(
            "La herramienta requiere únicamente "
            "root_id y query."
        )

    root_id = arguments.get("root_id")
    query = arguments.get("query")

    if not isinstance(root_id, str):
        raise ValueError(
            "root_id debe ser una cadena."
        )

    if not isinstance(query, str):
        raise ValueError(
            "query debe ser una cadena."
        )

    query = query.strip()

    if len(query) < 2:
        raise ValueError(
            "La búsqueda debe contener al menos "
            "dos caracteres."
        )

    if len(query) > MAX_SEARCH_QUERY_LENGTH:
        raise ValueError(
            "La búsqueda supera la longitud permitida."
        )

    if any(
        ord(character) < 32
        for character in query
    ):
        raise ValueError(
            "La búsqueda contiene caracteres de control."
        )

    if not _normalize_search_text(query):
        raise ValueError(
            "La búsqueda no contiene caracteres válidos."
        )

    return root_id, query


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


def _entry_kind(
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


def _is_within_root(
    root_path: Path,
    candidate: Path,
) -> bool:
    return (
        candidate == root_path
        or root_path in candidate.parents
    )


def _build_search_result(
    root_path: Path,
    path: Path,
) -> tuple[dict[str, Any], str]:
    metadata = path.lstat()
    kind = _entry_kind(metadata)

    relative_path = path.relative_to(
        root_path
    ).as_posix()

    size_bytes = (
        int(metadata.st_size)
        if kind == "file"
        else None
    )

    modified_at = datetime.fromtimestamp(
        metadata.st_mtime,
        timezone.utc,
    ).isoformat()

    return (
        {
            "name": path.name,
            "relative_path": relative_path,
            "kind": kind,
            "size_bytes": size_bytes,
            "modified_at": modified_at,
        },
        kind,
    )


def _collect_file_search(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    root_id, query = _validate_search_arguments(
        arguments
    )

    root, _, root_path = (
        _resolve_authorized_directory(
            {
                "root_id": root_id,
                "relative_path": ".",
            }
        )
    )

    normalized_query = _normalize_search_text(
        query
    )

    results: list[dict[str, Any]] = []
    directory_stack = [root_path]

    visited_entry_count = 0
    excluded_directory_count = 0
    skipped_link_count = 0
    skipped_boundary_count = 0
    access_error_count = 0

    result_limit_reached = False
    visit_limit_reached = False

    stop_search = False

    while directory_stack and not stop_search:
        directory = directory_stack.pop()

        try:
            children = sorted(
                directory.iterdir(),
                key=lambda path: (
                    path.name.casefold(),
                    path.name,
                ),
            )
        except OSError:
            access_error_count += 1
            continue

        nested_directories: list[Path] = []

        for child in children:
            if (
                visited_entry_count
                >= MAX_VISITED_ENTRIES
            ):
                visit_limit_reached = True
                stop_search = True
                break

            visited_entry_count += 1

            try:
                result, kind = (
                    _build_search_result(
                        root_path,
                        child,
                    )
                )
            except (
                OSError,
                ValueError,
            ):
                access_error_count += 1
                continue

            if normalized_query in (
                _normalize_search_text(
                    result["name"]
                )
            ):
                if len(results) >= MAX_SEARCH_RESULTS:
                    result_limit_reached = True
                    stop_search = True
                    break

                results.append(result)

            if kind == "symlink":
                skipped_link_count += 1
                continue

            if kind != "directory":
                continue

            if (
                child.name.casefold()
                in EXCLUDED_DIRECTORY_NAMES
            ):
                excluded_directory_count += 1
                continue

            try:
                resolved_child = child.resolve(
                    strict=True
                )
            except OSError:
                access_error_count += 1
                continue

            if not _is_within_root(
                root_path,
                resolved_child,
            ):
                skipped_boundary_count += 1
                continue

            nested_directories.append(
                resolved_child
            )

        directory_stack.extend(
            reversed(nested_directories)
        )

    results.sort(
        key=lambda result: (
            result["relative_path"].casefold(),
            result["relative_path"],
        )
    )

    truncated = (
        result_limit_reached
        or visit_limit_reached
    )

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "root_id": root.root_id,
        "root_display_name": root.display_name,
        "query": query,
        "visited_entry_count": (
            visited_entry_count
        ),
        "returned_count": len(results),
        "excluded_directory_count": (
            excluded_directory_count
        ),
        "skipped_link_count": (
            skipped_link_count
        ),
        "skipped_boundary_count": (
            skipped_boundary_count
        ),
        "access_error_count": (
            access_error_count
        ),
        "result_limit_reached": (
            result_limit_reached
        ),
        "visit_limit_reached": (
            visit_limit_reached
        ),
        "truncated": truncated,
        "results": results,
    }


async def execute_file_search(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _collect_file_search,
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


def _verify_file_search(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        _, requested_query = (
            _validate_search_arguments(
                arguments
            )
        )
    except Exception:
        requested_query = ""
        issues.append(
            "Los argumentos de búsqueda no son válidos."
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
                    "La búsqueda no corresponde a "
                    "una captura reciente."
                )
    except (
        KeyError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal no es válida."
        )

    results = output.get("results")

    if not isinstance(results, list):
        issues.append(
            "La lista de resultados no es válida."
        )
        results = []

    reported_paths: list[str] = []
    normalized_query = _normalize_search_text(
        requested_query
    )

    for result in results:
        if not isinstance(result, dict):
            issues.append(
                "La búsqueda contiene un resultado "
                "inválido."
            )
            continue

        name = result.get("name")
        relative_path = result.get(
            "relative_path"
        )

        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or "\\" in name
            or name in {".", ".."}
        ):
            issues.append(
                "La búsqueda contiene un nombre "
                "no válido."
            )
            continue

        if (
            not isinstance(relative_path, str)
            or not relative_path
            or "\\" in relative_path
        ):
            issues.append(
                f"La ruta informada para {name} "
                "no es válida."
            )
            continue

        parsed_path = PurePosixPath(
            relative_path
        )

        if (
            parsed_path.is_absolute()
            or ".." in parsed_path.parts
            or parsed_path.name != name
        ):
            issues.append(
                f"La ruta informada para {name} "
                "no permanece dentro de la raíz."
            )
            continue

        reported_paths.append(
            relative_path
        )

        if result.get("kind") not in {
            "file",
            "directory",
            "symlink",
            "other",
        }:
            issues.append(
                f"El tipo informado para {name} "
                "no es válido."
            )

        size_bytes = result.get(
            "size_bytes"
        )

        if result.get("kind") == "file":
            if (
                not isinstance(size_bytes, int)
                or isinstance(size_bytes, bool)
                or size_bytes < 0
            ):
                issues.append(
                    f"El tamaño informado para {name} "
                    "no es válido."
                )
        elif size_bytes is not None:
            issues.append(
                f"El resultado {name} no debería "
                "informar un tamaño de archivo."
            )

        if not _is_valid_datetime(
            result.get("modified_at")
        ):
            issues.append(
                f"La fecha informada para {name} "
                "no es válida."
            )

        if (
            normalized_query
            and normalized_query
            not in _normalize_search_text(name)
        ):
            issues.append(
                f"El nombre {name} no coincide con "
                "la búsqueda solicitada."
            )

    expected_order = sorted(
        reported_paths,
        key=lambda path: (
            path.casefold(),
            path,
        ),
    )

    if reported_paths != expected_order:
        issues.append(
            "Los resultados no están ordenados "
            "determinísticamente."
        )

    if len(reported_paths) != len(
        set(reported_paths)
    ):
        issues.append(
            "La búsqueda contiene rutas duplicadas."
        )

    returned_count = output.get(
        "returned_count"
    )

    if (
        not isinstance(returned_count, int)
        or isinstance(returned_count, bool)
        or returned_count != len(results)
    ):
        issues.append(
            "La cantidad de resultados devueltos "
            "no coincide."
        )

    if len(results) > MAX_SEARCH_RESULTS:
        issues.append(
            "La búsqueda supera el límite de "
            "resultados."
        )

    result_limit_reached = output.get(
        "result_limit_reached"
    )
    visit_limit_reached = output.get(
        "visit_limit_reached"
    )
    truncated = output.get("truncated")

    if not isinstance(
        result_limit_reached,
        bool,
    ):
        issues.append(
            "El indicador del límite de resultados "
            "no es válido."
        )

    if not isinstance(
        visit_limit_reached,
        bool,
    ):
        issues.append(
            "El indicador del límite de recorrido "
            "no es válido."
        )

    if (
        isinstance(result_limit_reached, bool)
        and isinstance(visit_limit_reached, bool)
        and truncated
        != (
            result_limit_reached
            or visit_limit_reached
        )
    ):
        issues.append(
            "El indicador de truncamiento no coincide."
        )

    try:
        observed = _collect_file_search(
            arguments
        )
    except Exception:
        observed = None
        issues.append(
            "No fue posible repetir la búsqueda "
            "en la raíz autorizada."
        )

    if observed is not None:
        for field in (
            "root_id",
            "root_display_name",
            "query",
            "visited_entry_count",
            "returned_count",
            "excluded_directory_count",
            "skipped_link_count",
            "skipped_boundary_count",
            "access_error_count",
            "result_limit_reached",
            "visit_limit_reached",
            "truncated",
        ):
            if output.get(field) != observed.get(
                field
            ):
                issues.append(
                    f"El campo {field} no coincide "
                    "con la comprobación actual."
                )

        if results != observed["results"]:
            issues.append(
                "Los resultados no coinciden con "
                "la búsqueda comprobada."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "La búsqueda en la carpeta autorizada "
            "fue verificada."
            if passed
            else
            "La búsqueda en la carpeta no superó "
            "la verificación."
        ),
        evidence={
            "root_id": output.get("root_id"),
            "query": output.get("query"),
            "reported_result_count": (
                output.get("returned_count")
            ),
            "truncated": output.get(
                "truncated"
            ),
            "issues": issues,
        },
    )


async def verify_file_search(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_file_search,
        arguments,
        output,
    )