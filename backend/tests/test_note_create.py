import asyncio

import pytest

from app import database
from app.tools import note_create
from app.tools.builtin import (
    NOTE_CREATE_TOOL_NAME,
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


def build_arguments() -> dict:
    return {
        "title": "  PrÃ³ximo paso  ",
        "content": "  Integrar notes.create.  ",
    }

def test_note_create_is_registered() -> None:
    register_builtin_tools()

    assert NOTE_CREATE_TOOL_NAME == "notes.create"
    assert (
        tool_executor_registry.get(
            NOTE_CREATE_TOOL_NAME
        )
        is note_create.execute_note_create
    )
    assert (
        tool_verifier_registry.get(
            NOTE_CREATE_TOOL_NAME
        )
        is note_create.verify_note_create
    )

    contract = tool_registry.get(
        NOTE_CREATE_TOOL_NAME
    )

    assert contract is not None
    assert contract.risk_level == ToolRiskLevel.LOW
    assert (
        contract.confirmation_mode
        == ConfirmationMode.ALWAYS
    )
    assert (
        contract.input_schema["properties"][
            "content"
        ]["maxLength"]
        == 4_000
    )

def test_creates_and_persists_note(
    note_database,
) -> None:
    result = asyncio.run(
        note_create.execute_note_create(
            build_arguments()
        )
    )

    assert result["note_id"]
    assert result["title"] == "PrÃ³ximo paso"
    assert result["content"] == (
        "Integrar notes.create."
    )
    assert result["is_active"] is True
    assert result["created_at"] == result["updated_at"]

    persisted = database.get_note_record(
        result["note_id"]
    )

    assert persisted == result


@pytest.mark.parametrize(
    "arguments",
    (
        {},
        {
            "title": "Nota",
            "content": "Contenido",
            "unexpected": True,
        },
        {
            "title": 123,
            "content": "Contenido",
        },
        {
            "title": "Nota",
            "content": None,
        },
        {
            "title": " ",
            "content": "Contenido",
        },
        {
            "title": "Nota",
            "content": " ",
        },
    ),
)
def test_rejects_invalid_note_creation_arguments(
    note_database,
    arguments,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            note_create.execute_note_create(arguments)
        )


def test_verifier_accepts_persisted_note(
    note_database,
) -> None:
    arguments = build_arguments()
    output = asyncio.run(
        note_create.execute_note_create(arguments)
    )

    verification = asyncio.run(
        note_create.verify_note_create(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "database_record_found"
        ]
        is True
    )


def test_verifier_rejects_tampered_note(
    note_database,
) -> None:
    arguments = build_arguments()
    output = asyncio.run(
        note_create.execute_note_create(arguments)
    )
    output["content"] = "Contenido alterado."

    verification = asyncio.run(
        note_create.verify_note_create(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La nota creada no coincide con la solicitud "
        "confirmada."
        in verification.evidence["issues"]
    )
    assert (
        "El resultado no coincide con la nota "
        "persistida."
        in verification.evidence["issues"]
    )