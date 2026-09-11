import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from app.tools import system_processes
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "system.inspect_processes"


class FakeProcess:
    def __init__(
        self,
        *,
        pid: int,
        name: str,
        status: str = "running",
        command_line: list[str] | None = None,
    ) -> None:
        self.info = {
            "pid": pid,
            "name": name,
            "status": status,
        }
        self._command_line = command_line or []
        self.cmdline_calls = 0

    def cmdline(self) -> list[str]:
        self.cmdline_calls += 1
        return list(self._command_line)


def build_valid_output() -> dict:
    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "components": [
            {
                "component": "desktop",
                "display_name": (
                    "Aplicación de escritorio"
                ),
                "running": True,
                "instance_count": 1,
            },
            {
                "component": "core",
                "display_name": "Núcleo local",
                "running": True,
                "instance_count": 1,
            },
            {
                "component": "ollama",
                "display_name": "Ollama",
                "running": True,
                "instance_count": 1,
            },
            {
                "component": "watchdog",
                "display_name": (
                    "Supervisor independiente"
                ),
                "running": False,
                "instance_count": 0,
            },
        ],
        "processes": [
            {
                "component": "desktop",
                "name": "nara.exe",
                "pid": 100,
                "status": "running",
            },
            {
                "component": "core",
                "name": "python.exe",
                "pid": 200,
                "status": "running",
            },
            {
                "component": "ollama",
                "name": "ollama.exe",
                "pid": 300,
                "status": "running",
            },
        ],
        "access_denied_count": 0,
    }


def test_system_processes_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is system_processes.execute_system_processes
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is system_processes.verify_system_processes
    )


def test_classifies_only_relevant_processes() -> None:
    assert (
        system_processes._classify_process(
            "nara.exe"
        )
        == "desktop"
    )
    assert (
        system_processes._classify_process(
            "ollama.exe"
        )
        == "ollama"
    )
    assert (
        system_processes._classify_process(
            "python.exe",
            [
                "python.exe",
                "-m",
                "uvicorn",
                "app.main:app",
            ],
        )
        == "core"
    )
    assert (
        system_processes._classify_process(
            "python.exe",
            [
                "python.exe",
                "backend/run_watchdog.py",
            ],
        )
        == "watchdog"
    )
    assert (
        system_processes._classify_process(
            "chrome.exe"
        )
        is None
    )


def test_collects_relevant_processes_without_commands(
    monkeypatch,
) -> None:
    desktop = FakeProcess(
        pid=100,
        name="nara.exe",
    )
    core = FakeProcess(
        pid=200,
        name="python.exe",
        command_line=[
            "python.exe",
            "-m",
            "uvicorn",
            "app.main:app",
        ],
    )
    ollama = FakeProcess(
        pid=300,
        name="ollama.exe",
    )
    unrelated = FakeProcess(
        pid=400,
        name="chrome.exe",
    )

    def fake_process_iter(
        attrs,
        ad_value=None,
    ):
        assert "cmdline" not in attrs
        assert ad_value is None

        return [
            desktop,
            core,
            ollama,
            unrelated,
        ]

    monkeypatch.setattr(
        system_processes.psutil,
        "process_iter",
        fake_process_iter,
    )

    result = (
        system_processes._collect_relevant_processes()
    )

    assert [
        process["component"]
        for process in result["processes"]
    ] == [
        "core",
        "desktop",
        "ollama",
    ]
    assert all(
        "command_line" not in process
        for process in result["processes"]
    )

    assert core.cmdline_calls == 1
    assert unrelated.cmdline_calls == 0

    components = {
        component["component"]: component
        for component in result["components"]
    }

    assert components["desktop"]["running"] is True
    assert components["core"]["running"] is True
    assert components["ollama"]["running"] is True
    assert components["watchdog"]["running"] is False


def test_verifier_accepts_consistent_snapshot(
    monkeypatch,
) -> None:
    output = build_valid_output()

    monkeypatch.setattr(
        system_processes,
        "_collect_relevant_processes",
        build_valid_output,
    )

    verification = asyncio.run(
        system_processes.verify_system_processes(
            {},
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_inconsistent_summary(
    monkeypatch,
) -> None:
    output = build_valid_output()

    output["components"][1]["instance_count"] = 0
    output["components"][1]["running"] = False

    monkeypatch.setattr(
        system_processes,
        "_collect_relevant_processes",
        build_valid_output,
    )

    verification = asyncio.run(
        system_processes.verify_system_processes(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El conteo de core no coincide."
        in verification.evidence["issues"]
    )
    assert (
        "El estado de core no coincide."
        in verification.evidence["issues"]
    )