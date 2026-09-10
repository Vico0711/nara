import asyncio
from datetime import datetime, timezone

from app.tools import system_gpu
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "system.inspect_gpu"


def build_adapters() -> list[dict]:
    return [
        {
            "name": "AMD Radeon(TM) Graphics",
            "vendor": "amd",
            "windows_reported_memory_bytes": 536_870_912,
            "driver_version": "30.0.13002.19003",
            "video_processor": "AMD Radeon Graphics Processor",
        },
        {
            "name": "NVIDIA GeForce RTX 3050 Ti Laptop GPU",
            "vendor": "nvidia",
            "windows_reported_memory_bytes": 4_293_918_720,
            "driver_version": "32.0.16.1047",
            "video_processor": (
                "NVIDIA GeForce RTX 3050 Ti Laptop GPU"
            ),
        },
    ]


def build_nvidia_snapshot() -> dict:
    return {
        "status": "success",
        "gpus": [
            {
                "index": 0,
                "name": (
                    "NVIDIA GeForce RTX 3050 Ti Laptop GPU"
                ),
                "driver_version": "610.47",
                "memory_total_mib": 4096,
                "memory_used_mib": 0,
                "memory_free_mib": 3962,
                "utilization_percent": 0.0,
                "temperature_c": 46.0,
                "power_draw_w": 14.35,
            }
        ],
    }


def build_valid_output() -> dict:
    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "adapters": build_adapters(),
        "nvidia_smi": build_nvidia_snapshot(),
    }


def configure_gpu_sources(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        system_gpu,
        "_collect_windows_adapters",
        build_adapters,
    )
    monkeypatch.setattr(
        system_gpu,
        "_collect_nvidia_snapshot",
        build_nvidia_snapshot,
    )
    monkeypatch.setattr(
        system_gpu,
        "_find_nvidia_smi",
        lambda: "nvidia-smi",
    )


def test_system_gpu_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is system_gpu.execute_system_gpu
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is system_gpu.verify_system_gpu
    )


def test_collects_gpu_information(
    monkeypatch,
) -> None:
    configure_gpu_sources(monkeypatch)

    result = system_gpu._collect_gpu_information()

    captured_at = datetime.fromisoformat(
        result["captured_at"]
    )

    assert captured_at.tzinfo is not None
    assert result["adapters"] == build_adapters()
    assert result["nvidia_smi"] == build_nvidia_snapshot()


def test_verifier_accepts_consistent_gpu_data(
    monkeypatch,
) -> None:
    configure_gpu_sources(monkeypatch)

    verification = asyncio.run(
        system_gpu.verify_system_gpu(
            {},
            build_valid_output(),
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_adapter_mismatch(
    monkeypatch,
) -> None:
    configure_gpu_sources(monkeypatch)
    output = build_valid_output()

    output["adapters"][0]["driver_version"] = "incorrecto"

    verification = asyncio.run(
        system_gpu.verify_system_gpu(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El inventario de GPU no coincide con Windows."
        in verification.evidence["issues"]
    )


def test_verifier_rejects_invalid_nvidia_metrics(
    monkeypatch,
) -> None:
    configure_gpu_sources(monkeypatch)
    output = build_valid_output()

    nvidia_gpu = output["nvidia_smi"]["gpus"][0]
    nvidia_gpu["memory_used_mib"] = 5000
    nvidia_gpu["utilization_percent"] = 125.0

    verification = asyncio.run(
        system_gpu.verify_system_gpu(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La memoria NVIDIA usada supera el total."
        in verification.evidence["issues"]
    )
    assert (
        "El uso de GPU está fuera de rango."
        in verification.evidence["issues"]
    )