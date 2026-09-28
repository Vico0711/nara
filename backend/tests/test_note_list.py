import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import database
from app.tools import note_list
from app.tools.builtin import (
    NOTE_LIST_TOOL_NAME,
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

def test_note_list_is_registered() -> None:
    register_builtin_tools()

    assert NOTE_LIST_TOOL_NAME == "notes.list"
    assert (
        tool_executor_registry.get(
            NOTE_LIST_TOOL_NAME
        )
        is note_list.execute_note_list
    )
    assert (
        tool_verifier_registry.get(
            NOTE_LIST_TOOL_NAME
        )
        is note_list.verify_note_list
    )

    contract = tool_registry.get(
        NOTE_LIST_TOOL_NAME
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
        contract.output_schema["properties"][
            "notes"
        ]["items"]["properties"][
            "content_preview"
        ]["maxLength"]
        == 200
    )

def test_collects_empty_note_list(
    note_database,
) -> None:
    result = note_list._collect_note_list({})

    assert result["limit"] == 20
    assert result["note_count"] == 0
    assert result["notes"] == []
    assert result["captured_at"]


def test_collects_note_summaries_with_limit(
    note_database,
) -> None:
    database.create_note_record(
        title="Primera",
        content="Contenido breve.",
    )
    recent = database.create_note_record(
        title="Reciente",
        content="x" * 250,
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE notes
            SET updated_at = ?
            WHERE note_id = ?
            """,
            (
                "2099-01-01T00:00:00+00:00",
                recent["note_id"],
            ),
        )

    result = note_list._collect_note_list(
        {"limit": 1}
    )

    assert result["limit"] == 1
    assert result["note_count"] == 1
    assert result["notes"][0]["title"] == "Reciente"
    assert "content" not in result["notes"][0]
    assert len(
        result["notes"][0]["content_preview"]
    ) == 200
    assert result["notes"][0][
        "content_preview"
    ].endswith("...")


@pytest.mark.parametrize(
    "arguments",
    (
        {"unexpected": True},
        {"limit": True},
        {"limit": 0},
        {"limit": 51},
        {"limit": "10"},
    ),
)
def test_rejects_invalid_note_list_arguments(
    note_database,
    arguments,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            note_list.execute_note_list(arguments)
        )


def test_verifier_accepts_consistent_note_list(
    note_database,
) -> None:
    database.create_note_record(
        title="NARA",
        content="Continuar la herramienta de notas.",
    )
    arguments = {"limit": 10}
    output = asyncio.run(
        note_list.execute_note_list(arguments)
    )

    verification = asyncio.run(
        note_list.verify_note_list(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "observed_note_count"
        ]
        == 1
    )


def test_verifier_rejects_changed_or_stale_list(
    note_database,
) -> None:
    database.create_note_record(
        title="NARA",
        content="Nota inicial.",
    )
    output = asyncio.run(
        note_list.execute_note_list({})
    )
    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()

    database.create_note_record(
        title="Cambio posterior",
        content="Esta nota cambia la observaciÃ³n.",
    )

    verification = asyncio.run(
        note_list.verify_note_list(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El listado de notas no corresponde a una "
        "captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "Las notas guardadas cambiaron o no coinciden "
        "con la verificaciÃ³n."
        in verification.evidence["issues"]
    )