import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import database
from app.tools import note_get
from app.tools.builtin import (
    NOTE_GET_TOOL_NAME,
    register_builtin_tools,
)
from app.tools.contracts import (
    ConfirmationMode,
    ToolRiskLevel,
)
from app.tools.registry import tool_registry
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


@pytest.fixture
def note_database(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-test.db",
    )
    database.initialize_database()

def test_note_get_is_registered() -> None:
    register_builtin_tools()

    assert NOTE_GET_TOOL_NAME == "notes.get"
    assert (
        tool_executor_registry.get(
            NOTE_GET_TOOL_NAME
        )
        is note_get.execute_note_get
    )
    assert (
        tool_verifier_registry.get(
            NOTE_GET_TOOL_NAME
        )
        is note_get.verify_note_get
    )

    contract = tool_registry.get(
        NOTE_GET_TOOL_NAME
    )

    assert contract is not None
    assert (
        contract.risk_level
        == ToolRiskLevel.READ_ONLY
    )
    assert (
        contract.confirmation_mode
        == ConfirmationMode.NEVER
    )
    assert (
        contract.input_schema["properties"][
            "note_id"
        ]["maxLength"]
        == 100
    )

def test_gets_active_note(
    note_database,
) -> None:
    created = database.create_note_record(
        title="NARA",
        content="Contenido completo de la nota.",
    )

    result = asyncio.run(
        note_get.execute_note_get(
            {"note_id": created["note_id"]}
        )
    )

    assert result["found"] is True
    assert result["note_id"] == created["note_id"]
    assert result["note"] == created
    assert result["checked_at"]


def test_reports_missing_or_inactive_note(
    note_database,
) -> None:
    created = database.create_note_record(
        title="Inactiva",
        content="Esta nota serÃ¡ desactivada.",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE notes
            SET is_active = 0
            WHERE note_id = ?
            """,
            (created["note_id"],),
        )

    result = asyncio.run(
        note_get.execute_note_get(
            {"note_id": created["note_id"]}
        )
    )

    assert result["found"] is False
    assert result["note"] is None


@pytest.mark.parametrize(
    "arguments",
    (
        {},
        {"note_id": "id", "unexpected": True},
        {"note_id": None},
        {"note_id": " "},
        {"note_id": "x" * 101},
    ),
)
def test_rejects_invalid_note_get_arguments(
    note_database,
    arguments,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            note_get.execute_note_get(arguments)
        )


def test_verifier_accepts_found_and_missing_notes(
    note_database,
) -> None:
    created = database.create_note_record(
        title="NARA",
        content="Nota encontrada.",
    )

    for note_id in (
        created["note_id"],
        "nota-inexistente",
    ):
        arguments = {"note_id": note_id}
        output = asyncio.run(
            note_get.execute_note_get(arguments)
        )
        verification = asyncio.run(
            note_get.verify_note_get(
                arguments,
                output,
            )
        )

        assert verification.passed is True
        assert verification.evidence["issues"] == []


def test_verifier_rejects_tampered_or_stale_result(
    note_database,
) -> None:
    created = database.create_note_record(
        title="NARA",
        content="Nota original.",
    )
    arguments = {"note_id": created["note_id"]}
    output = asyncio.run(
        note_get.execute_note_get(arguments)
    )
    output["checked_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()
    output["note"]["content"] = "Nota alterada."

    verification = asyncio.run(
        note_get.verify_note_get(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La consulta de la nota no corresponde a una "
        "observaciÃ³n reciente."
        in verification.evidence["issues"]
    )
    assert (
        "La nota reportada cambiÃ³ o no coincide con la "
        "segunda observaciÃ³n."
        in verification.evidence["issues"]
    )