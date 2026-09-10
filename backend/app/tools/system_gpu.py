import asyncio
import csv
import json
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from .runtime import VerificationResult


POWERSHELL_GPU_QUERY = (
    "$OutputEncoding = [Console]::OutputEncoding = "
    "[System.Text.UTF8Encoding]::new($false); "
    "Get-CimInstance Win32_VideoController | "
    "Select-Object Name,AdapterRAM,DriverVersion,VideoProcessor | "
    "ConvertTo-Json -Compress"
)

NVIDIA_QUERY_FIELDS = (
    "index,name,driver_version,"
    "memory.total,memory.used,memory.free,"
    "utilization.gpu,temperature.gpu,power.draw"
)


def _run_command(
    executable: str,
    arguments: list[str],
    timeout_seconds: float,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [executable, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        check=False,
        creationflags=getattr(
            subprocess,
            "CREATE_NO_WINDOW",
            0,
        ),
    )


def _optional_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    cleaned = value.strip()

    return cleaned or None


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None

    return parsed if parsed >= 0 else None


def _optional_float(value: str) -> float | None:
    cleaned = value.strip()

    if not cleaned:
        return None

    try:
        return float(cleaned)
    except ValueError:
        return None


def _optional_metric_int(value: str) -> int | None:
    parsed = _optional_float(value)

    if parsed is None or parsed < 0:
        return None

    return round(parsed)


def _detect_vendor(
    name: str,
    video_processor: str | None,
) -> str:
    combined = " ".join(
        part
        for part in (name, video_processor)
        if part
    ).casefold()

    if "nvidia" in combined:
        return "nvidia"

    if "amd" in combined or "radeon" in combined:
        return "amd"

    if "intel" in combined:
        return "intel"

    return "unknown"


def _find_powershell() -> str | None:
    return (
        shutil.which("powershell.exe")
        or shutil.which("powershell")
    )


def _find_nvidia_smi() -> str | None:
    return shutil.which("nvidia-smi")


def _collect_windows_adapters() -> list[dict[str, Any]]:
    powershell = _find_powershell()

    if powershell is None:
        raise RuntimeError(
            "PowerShell no está disponible para consultar las GPU."
        )

    try:
        completed = _run_command(
            powershell,
            [
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                POWERSHELL_GPU_QUERY,
            ],
            timeout_seconds=5,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            "Windows tardó demasiado en consultar las GPU."
        ) from error

    if completed.returncode != 0:
        raise RuntimeError(
            "Windows no pudo consultar los adaptadores gráficos."
        )

    raw_output = completed.stdout.lstrip("\ufeff").strip()

    if not raw_output:
        raise RuntimeError(
            "Windows no devolvió información de las GPU."
        )

    try:
        decoded = json.loads(raw_output)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            "Windows devolvió información de GPU no válida."
        ) from error

    items = decoded if isinstance(decoded, list) else [decoded]
    adapters: list[dict[str, Any]] = []

    for item in items:
        if not isinstance(item, dict):
            continue

        name = _optional_string(item.get("Name"))

        if name is None:
            continue

        video_processor = _optional_string(
            item.get("VideoProcessor")
        )

        adapters.append(
            {
                "name": name,
                "vendor": _detect_vendor(
                    name,
                    video_processor,
                ),
                "windows_reported_memory_bytes": _optional_int(
                    item.get("AdapterRAM")
                ),
                "driver_version": _optional_string(
                    item.get("DriverVersion")
                ),
                "video_processor": video_processor,
            }
        )

    if not adapters:
        raise RuntimeError(
            "No se encontraron adaptadores gráficos."
        )

    return sorted(
        adapters,
        key=lambda adapter: adapter["name"].casefold(),
    )


def _collect_nvidia_snapshot() -> dict[str, Any]:
    nvidia_smi = _find_nvidia_smi()

    if nvidia_smi is None:
        return {
            "status": "unavailable",
            "gpus": [],
        }

    try:
        completed = _run_command(
            nvidia_smi,
            [
                f"--query-gpu={NVIDIA_QUERY_FIELDS}",
                "--format=csv,noheader,nounits",
            ],
            timeout_seconds=4,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "query_failed",
            "gpus": [],
        }

    if completed.returncode != 0:
        return {
            "status": "query_failed",
            "gpus": [],
        }

    rows = csv.reader(completed.stdout.splitlines())
    gpus: list[dict[str, Any]] = []

    for row in rows:
        if not row:
            continue

        if len(row) != 9:
            return {
                "status": "query_failed",
                "gpus": [],
            }

        try:
            index = int(row[0].strip())
        except ValueError:
            return {
                "status": "query_failed",
                "gpus": [],
            }

        name = row[1].strip()

        if not name:
            return {
                "status": "query_failed",
                "gpus": [],
            }

        gpus.append(
            {
                "index": index,
                "name": name,
                "driver_version": (
                    row[2].strip() or None
                ),
                "memory_total_mib": (
                    _optional_metric_int(row[3])
                ),
                "memory_used_mib": (
                    _optional_metric_int(row[4])
                ),
                "memory_free_mib": (
                    _optional_metric_int(row[5])
                ),
                "utilization_percent": (
                    _optional_float(row[6])
                ),
                "temperature_c": (
                    _optional_float(row[7])
                ),
                "power_draw_w": (
                    _optional_float(row[8])
                ),
            }
        )

    if not gpus:
        return {
            "status": "query_failed",
            "gpus": [],
        }

    return {
        "status": "success",
        "gpus": sorted(
            gpus,
            key=lambda gpu: gpu["index"],
        ),
    }


def _collect_gpu_information() -> dict[str, Any]:
    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "adapters": _collect_windows_adapters(),
        "nvidia_smi": _collect_nvidia_snapshot(),
    }


async def execute_system_gpu(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    return await asyncio.to_thread(
        _collect_gpu_information
    )


def _adapter_signature(
    adapter: dict[str, Any],
) -> tuple[Any, ...]:
    return (
        adapter["name"].casefold(),
        adapter["vendor"],
        adapter["windows_reported_memory_bytes"],
        adapter["driver_version"],
        adapter["video_processor"],
    )


def _verify_gpu_information(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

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
                    "La lectura de GPU no es reciente."
                )
    except (TypeError, ValueError):
        issues.append(
            "La marca temporal de GPU no es válida."
        )

    try:
        observed_adapters = _collect_windows_adapters()
    except RuntimeError:
        observed_adapters = []
        issues.append(
            "No fue posible repetir el inventario de GPU."
        )

    expected_signatures = Counter(
        _adapter_signature(adapter)
        for adapter in output["adapters"]
    )
    observed_signatures = Counter(
        _adapter_signature(adapter)
        for adapter in observed_adapters
    )

    if expected_signatures != observed_signatures:
        issues.append(
            "El inventario de GPU no coincide con Windows."
        )

    nvidia_snapshot = output["nvidia_smi"]
    nvidia_status = nvidia_snapshot["status"]
    nvidia_gpus = nvidia_snapshot["gpus"]

    if nvidia_status == "success":
        if _find_nvidia_smi() is None:
            issues.append(
                "El proveedor NVIDIA ya no está disponible."
            )

        if not nvidia_gpus:
            issues.append(
                "La consulta NVIDIA no contiene GPU."
            )
    elif nvidia_gpus:
        issues.append(
            "Se recibieron métricas NVIDIA con un estado inválido."
        )

    adapter_names = {
        adapter["name"].casefold()
        for adapter in output["adapters"]
    }

    for gpu in nvidia_gpus:
        if gpu["name"].casefold() not in adapter_names:
            issues.append(
                "Una GPU de NVIDIA no aparece en Windows."
            )

        total = gpu["memory_total_mib"]
        used = gpu["memory_used_mib"]
        free = gpu["memory_free_mib"]
        utilization = gpu["utilization_percent"]
        temperature = gpu["temperature_c"]
        power_draw = gpu["power_draw_w"]

        if total is not None:
            if used is not None and used > total:
                issues.append(
                    "La memoria NVIDIA usada supera el total."
                )

            if free is not None and free > total:
                issues.append(
                    "La memoria NVIDIA libre supera el total."
                )

            if (
                used is not None
                and free is not None
                and used + free > total
            ):
                issues.append(
                    "La memoria NVIDIA no es consistente."
                )

        if (
            utilization is not None
            and not 0 <= utilization <= 100
        ):
            issues.append(
                "El uso de GPU está fuera de rango."
            )

        if (
            temperature is not None
            and not -100 <= temperature <= 250
        ):
            issues.append(
                "La temperatura de GPU está fuera de rango."
            )

        if power_draw is not None and power_draw < 0:
            issues.append(
                "El consumo de GPU no puede ser negativo."
            )

    passed = not issues

    if passed and nvidia_status == "success":
        summary = (
            "El inventario y las métricas de GPU "
            "fueron verificados."
        )
    elif passed:
        summary = (
            "El inventario de GPU fue verificado; "
            "las métricas dinámicas no estaban disponibles."
        )
    else:
        summary = (
            "La información de GPU no superó "
            "la verificación."
        )

    return VerificationResult(
        passed=passed,
        summary=summary,
        evidence={
            "observed_adapters": [
                adapter["name"]
                for adapter in observed_adapters
            ],
            "nvidia_provider_detected": (
                _find_nvidia_smi() is not None
            ),
            "nvidia_status": nvidia_status,
            "issues": issues,
        },
    )


async def verify_system_gpu(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    return await asyncio.to_thread(
        _verify_gpu_information,
        output,
    )