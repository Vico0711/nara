from typing import Any

from ..database import get_database_status
from ..ollama_client import ollama_client
from .runtime import VerificationResult


def _database_is_online() -> bool:
    try:
        get_database_status()
    except Exception:
        return False

    return True


async def execute_system_status(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    ollama_status = await ollama_client.get_status()

    return {
        "core_online": True,
        "ollama_online": ollama_status.online,
        "database_online": _database_is_online(),
    }


async def verify_system_status(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    fresh_ollama_status = await ollama_client.get_status()

    expected_status = {
        "core_online": True,
        "ollama_online": fresh_ollama_status.online,
        "database_online": _database_is_online(),
    }

    matches = output == expected_status

    return VerificationResult(
        passed=matches,
        summary=(
            "El estado de los componentes fue comprobado nuevamente."
            if matches
            else "El estado obtenido no coincide con la verificación."
        ),
        evidence={
            "checked_components": [
                "core",
                "ollama",
                "database",
            ],
            "expected_status": expected_status,
        },
    )