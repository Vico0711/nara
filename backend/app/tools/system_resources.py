import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from .runtime import VerificationResult


def _primary_storage_path() -> str:
    home_anchor = Path.home().anchor

    if home_anchor:
        return home_anchor

    return os.path.abspath(os.sep)


def _collect_resources() -> dict[str, Any]:
    cpu_usage = psutil.cpu_percent(interval=0.2)
    physical_cores = psutil.cpu_count(logical=False)
    logical_cores = (
        psutil.cpu_count(logical=True)
        or os.cpu_count()
        or 1
    )

    memory = psutil.virtual_memory()

    storage_path = _primary_storage_path()
    storage = psutil.disk_usage(storage_path)

    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "cpu": {
            "usage_percent": round(float(cpu_usage), 1),
            "physical_cores": physical_cores,
            "logical_cores": logical_cores,
        },
        "memory": {
            "total_bytes": int(memory.total),
            "available_bytes": int(memory.available),
            "used_percent": round(float(memory.percent), 1),
        },
        "storage": {
            "path": storage_path,
            "total_bytes": int(storage.total),
            "free_bytes": int(storage.free),
            "used_percent": round(float(storage.percent), 1),
        },
    }


async def execute_system_resources(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    return await asyncio.to_thread(_collect_resources)


def _verify_resources(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    cpu = output["cpu"]
    memory = output["memory"]
    storage = output["storage"]

    try:
        captured_at = datetime.fromisoformat(
            output["captured_at"].replace("Z", "+00:00")
        )

        if captured_at.tzinfo is None:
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
                    "La lectura no corresponde a una captura reciente."
                )
    except ValueError:
        issues.append("La marca temporal no es válida.")

    observed_physical_cores = psutil.cpu_count(
        logical=False
    )
    observed_logical_cores = (
        psutil.cpu_count(logical=True)
        or os.cpu_count()
        or 1
    )

    if cpu["logical_cores"] != observed_logical_cores:
        issues.append(
            "La cantidad de núcleos lógicos no coincide."
        )

    if (
        observed_physical_cores is not None
        and cpu["physical_cores"]
        != observed_physical_cores
    ):
        issues.append(
            "La cantidad de núcleos físicos no coincide."
        )

    observed_memory = psutil.virtual_memory()

    if memory["total_bytes"] != int(observed_memory.total):
        issues.append(
            "La memoria total no coincide con el sistema."
        )

    if memory["available_bytes"] > memory["total_bytes"]:
        issues.append(
            "La memoria disponible supera la memoria total."
        )

    observed_storage_path = _primary_storage_path()
    observed_storage = psutil.disk_usage(
        observed_storage_path
    )

    if storage["path"] != observed_storage_path:
        issues.append(
            "La unidad consultada no es la unidad principal."
        )

    if storage["total_bytes"] != int(observed_storage.total):
        issues.append(
            "La capacidad de almacenamiento no coincide."
        )

    if storage["free_bytes"] > storage["total_bytes"]:
        issues.append(
            "El espacio libre supera la capacidad total."
        )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "Las métricas del equipo fueron verificadas."
            if passed
            else "Las métricas no superaron la verificación."
        ),
        evidence={
            "observed_physical_cores": (
                observed_physical_cores
            ),
            "observed_logical_cores": (
                observed_logical_cores
            ),
            "observed_memory_total_bytes": int(
                observed_memory.total
            ),
            "observed_storage_path": (
                observed_storage_path
            ),
            "observed_storage_total_bytes": int(
                observed_storage.total
            ),
            "issues": issues,
        },
    )


async def verify_system_resources(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_resources,
        output,
    )