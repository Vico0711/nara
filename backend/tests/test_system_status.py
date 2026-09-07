import asyncio

from app.schemas import OllamaStatusResponse
from app.tools import system_status
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


class FakeOllamaClient:
    def __init__(self, online: bool) -> None:
        self._online = online

    async def get_status(self) -> OllamaStatusResponse:
        return OllamaStatusResponse(
            service="ollama",
            online=self._online,
            model="llama3.1:latest",
            model_available=self._online,
        )


def test_builtin_tool_registration_is_idempotent() -> None:
    register_builtin_tools()
    register_builtin_tools()

    assert (
        tool_executor_registry.get("system.inspect_status")
        is system_status.execute_system_status
    )
    assert (
        tool_verifier_registry.get("system.inspect_status")
        is system_status.verify_system_status
    )


def test_execute_system_status_reports_online_components(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        system_status,
        "ollama_client",
        FakeOllamaClient(online=True),
    )
    monkeypatch.setattr(
        system_status,
        "get_database_status",
        lambda: (1, 3),
    )

    result = asyncio.run(
        system_status.execute_system_status({})
    )

    assert result == {
        "core_online": True,
        "ollama_online": True,
        "database_online": True,
    }


def test_execute_system_status_handles_database_failure(
    monkeypatch,
) -> None:
    def fail_database_status() -> tuple[int, int]:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(
        system_status,
        "ollama_client",
        FakeOllamaClient(online=True),
    )
    monkeypatch.setattr(
        system_status,
        "get_database_status",
        fail_database_status,
    )

    result = asyncio.run(
        system_status.execute_system_status({})
    )

    assert result["core_online"] is True
    assert result["ollama_online"] is True
    assert result["database_online"] is False


def test_verify_system_status_accepts_matching_result(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        system_status,
        "ollama_client",
        FakeOllamaClient(online=True),
    )
    monkeypatch.setattr(
        system_status,
        "get_database_status",
        lambda: (1, 3),
    )

    verification = asyncio.run(
        system_status.verify_system_status(
            {},
            {
                "core_online": True,
                "ollama_online": True,
                "database_online": True,
            },
        )
    )

    assert verification.passed is True
    assert verification.evidence["expected_status"] == {
        "core_online": True,
        "ollama_online": True,
        "database_online": True,
    }


def test_verify_system_status_rejects_mismatch(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        system_status,
        "ollama_client",
        FakeOllamaClient(online=False),
    )
    monkeypatch.setattr(
        system_status,
        "get_database_status",
        lambda: (1, 3),
    )

    verification = asyncio.run(
        system_status.verify_system_status(
            {},
            {
                "core_online": True,
                "ollama_online": True,
                "database_online": True,
            },
        )
    )

    assert verification.passed is False
    assert verification.evidence["expected_status"] == {
        "core_online": True,
        "ollama_online": False,
        "database_online": True,
    }