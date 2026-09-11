import asyncio
from collections import Counter
from datetime import datetime, timezone
from typing import Any

import psutil

from .runtime import VerificationResult


COMPONENT_DEFINITIONS = (
    ("desktop", "Aplicación de escritorio"),
    ("core", "Núcleo local"),
    ("ollama", "Ollama"),
    ("watchdog", "Supervisor independiente"),
)

COMPONENT_NAMES = {
    component: display_name
    for component, display_name in COMPONENT_DEFINITIONS
}

PYTHON_PROCESS_NAMES = {
    "python",
    "python.exe",
    "pythonw",
    "pythonw.exe",
    "uvicorn",
    "uvicorn.exe",
}


def _normalized_process_name(
    value: Any,
) -> str:
    return str(value or "").strip().casefold()


def _requires_command_line(
    name: str,
) -> bool:
    return (
        _normalized_process_name(name)
        in PYTHON_PROCESS_NAMES
    )


def _classify_process(
    name: str,
    command_line: list[str] | None = None,
) -> str | None:
    normalized_name = _normalized_process_name(name)

    if normalized_name in {"nara", "nara.exe"}:
        return "desktop"

    if normalized_name in {
        "nara-core",
        "nara-core.exe",
    }:
        return "core"

    if normalized_name.startswith("ollama"):
        return "ollama"

    if normalized_name not in PYTHON_PROCESS_NAMES:
        return None

    normalized_command = " ".join(
        str(part)
        for part in (command_line or [])
    ).casefold()

    if "run_watchdog.py" in normalized_command:
        return "watchdog"

    if (
        "uvicorn" in normalized_command
        and "app.main:app" in normalized_command
    ):
        return "core"

    return None


def _collect_relevant_processes() -> dict[str, Any]:
    relevant_processes: list[dict[str, Any]] = []
    access_denied_count = 0

    for process in psutil.process_iter(
        attrs=[
            "pid",
            "name",
            "status",
        ],
        ad_value=None,
    ):
        try:
            info = process.info
            name = str(info.get("name") or "")
            command_line: list[str] | None = None

            if _requires_command_line(name):
                try:
                    command_line = process.cmdline()
                except psutil.AccessDenied:
                    access_denied_count += 1
                    continue

            component = _classify_process(
                name,
                command_line,
            )

            if component is None:
                continue

            relevant_processes.append(
                {
                    "component": component,
                    "name": name,
                    "pid": int(info["pid"]),
                    "status": str(
                        info.get("status") or "unknown"
                    ),
                }
            )
        except (
            psutil.AccessDenied,
            psutil.NoSuchProcess,
            psutil.ZombieProcess,
        ):
            access_denied_count += 1

    relevant_processes.sort(
        key=lambda item: (
            item["component"],
            item["pid"],
        )
    )

    counts = Counter(
        process["component"]
        for process in relevant_processes
    )

    components = [
        {
            "component": component,
            "display_name": display_name,
            "running": counts[component] > 0,
            "instance_count": counts[component],
        }
        for component, display_name
        in COMPONENT_DEFINITIONS
    ]

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "components": components,
        "processes": relevant_processes,
        "access_denied_count": access_denied_count,
    }


async def execute_system_processes(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    return await asyncio.to_thread(
        _collect_relevant_processes
    )


def _verify_processes(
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
                    "La lectura no corresponde a "
                    "una captura reciente."
                )
    except (KeyError, TypeError, ValueError):
        issues.append(
            "La marca temporal no es válida."
        )

    components = output.get("components", [])
    processes = output.get("processes", [])

    reported_component_names = [
        item.get("component")
        for item in components
        if isinstance(item, dict)
    ]

    if set(reported_component_names) != set(
        COMPONENT_NAMES
    ):
        issues.append(
            "El resumen no incluye todos los "
            "componentes esperados."
        )

    if len(reported_component_names) != len(
        set(reported_component_names)
    ):
        issues.append(
            "El resumen contiene componentes duplicados."
        )

    reported_counts = Counter(
        process.get("component")
        for process in processes
        if isinstance(process, dict)
    )

    for component in components:
        if not isinstance(component, dict):
            continue

        component_name = component.get("component")

        if component_name not in COMPONENT_NAMES:
            continue

        expected_count = reported_counts[
            component_name
        ]

        if (
            component.get("display_name")
            != COMPONENT_NAMES[component_name]
        ):
            issues.append(
                "El nombre visible de "
                f"{component_name} no coincide."
            )

        if (
            component.get("instance_count")
            != expected_count
        ):
            issues.append(
                f"El conteo de {component_name} "
                "no coincide."
            )

        if (
            component.get("running")
            is not (expected_count > 0)
        ):
            issues.append(
                f"El estado de {component_name} "
                "no coincide."
            )

    observed = _collect_relevant_processes()

    observed_keys = {
        (
            process["component"],
            process["pid"],
        )
        for process in observed["processes"]
    }

    reported_keys = {
        (
            process["component"],
            process["pid"],
        )
        for process in processes
        if (
            isinstance(process, dict)
            and process.get("component")
            in COMPONENT_NAMES
            and isinstance(
                process.get("pid"),
                int,
            )
        )
    }

    missing_processes = sorted(
        reported_keys - observed_keys
    )

    if missing_processes:
        issues.append(
            "Uno o más procesos reportados dejaron "
            "de estar disponibles."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "Los procesos relevantes fueron verificados."
            if passed
            else (
                "Los procesos no superaron "
                "la verificación."
            )
        ),
        evidence={
            "reported_process_count": len(
                reported_keys
            ),
            "observed_process_count": len(
                observed_keys
            ),
            "missing_processes": [
                {
                    "component": component,
                    "pid": pid,
                }
                for component, pid
                in missing_processes
            ],
            "issues": issues,
        },
    )


async def verify_system_processes(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_processes,
        output,
    )