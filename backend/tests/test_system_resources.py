import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.tools import system_resources
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "system.inspect_resources"


def configure_observed_system(
    monkeypatch,
) -> None:
    def fake_cpu_count(
        logical: bool = True,
    ) -> int:
        return 16 if logical else 8

    def fake_cpu_percent(
        interval: float | None = None,
    ) -> float:
        assert interval == 0.2
        return 42.26

    def fake_disk_usage(path: str):
        assert path == "C:\\"

        return SimpleNamespace(
            total=1_000_000_000_000,
            free=250_000_000_000,
            percent=75.56,
        )

    monkeypatch.setattr(
        system_resources,
        "_primary_storage_path",
        lambda: "C:\\",
    )
    monkeypatch.setattr(
        system_resources.psutil,
        "cpu_count",
        fake_cpu_count,
    )
    monkeypatch.setattr(
        system_resources.psutil,
        "cpu_percent",
        fake_cpu_percent,
    )
    monkeypatch.setattr(
        system_resources.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(
            total=16_000_000_000,
            available=6_000_000_000,
            percent=62.34,
        ),
    )
    monkeypatch.setattr(
        system_resources.psutil,
        "disk_usage",
        fake_disk_usage,
    )


def build_valid_output() -> dict:
    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "cpu": {
            "usage_percent": 42.3,
            "physical_cores": 8,
            "logical_cores": 16,
        },
        "memory": {
            "total_bytes": 16_000_000_000,
            "available_bytes": 6_000_000_000,
            "used_percent": 62.3,
        },
        "storage": {
            "path": "C:\\",
            "total_bytes": 1_000_000_000_000,
            "free_bytes": 250_000_000_000,
            "used_percent": 75.6,
        },
    }


def test_system_resources_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is system_resources.execute_system_resources
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is system_resources.verify_system_resources
    )


def test_collects_system_resources(
    monkeypatch,
) -> None:
    configure_observed_system(monkeypatch)

    result = system_resources._collect_resources()

    captured_at = datetime.fromisoformat(
        result["captured_at"]
    )

    assert captured_at.tzinfo is not None
    assert result["cpu"] == {
        "usage_percent": 42.3,
        "physical_cores": 8,
        "logical_cores": 16,
    }
    assert result["memory"] == {
        "total_bytes": 16_000_000_000,
        "available_bytes": 6_000_000_000,
        "used_percent": 62.3,
    }
    assert result["storage"] == {
        "path": "C:\\",
        "total_bytes": 1_000_000_000_000,
        "free_bytes": 250_000_000_000,
        "used_percent": 75.6,
    }


def test_verifier_accepts_consistent_resources(
    monkeypatch,
) -> None:
    configure_observed_system(monkeypatch)

    verification = asyncio.run(
        system_resources.verify_system_resources(
            {},
            build_valid_output(),
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_static_mismatch(
    monkeypatch,
) -> None:
    configure_observed_system(monkeypatch)
    output = build_valid_output()

    output["cpu"]["logical_cores"] = 12
    output["memory"]["total_bytes"] = 15_000_000_000

    verification = asyncio.run(
        system_resources.verify_system_resources(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La cantidad de núcleos lógicos no coincide."
        in verification.evidence["issues"]
    )
    assert (
        "La memoria total no coincide con el sistema."
        in verification.evidence["issues"]
    )


def test_verifier_rejects_stale_or_inconsistent_data(
    monkeypatch,
) -> None:
    configure_observed_system(monkeypatch)
    output = build_valid_output()

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()
    output["memory"]["available_bytes"] = (
        17_000_000_000
    )

    verification = asyncio.run(
        system_resources.verify_system_resources(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La lectura no corresponde a una captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "La memoria disponible supera la memoria total."
        in verification.evidence["issues"]
    )