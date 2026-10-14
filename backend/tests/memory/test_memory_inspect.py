import asyncio

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from app import database
from app.memory.store import (
    create_memory_record,
)
from app.tools import memory_inspect


@pytest.fixture
def memory_database(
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
        tmp_path
        / "nara-memory-inspect-test.db",
    )

    database.initialize_database()


def create_test_memory(
    *,
    sensitivity: str = "standard",
) -> dict:
    return create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Editor preferido",
        content=(
            "El editor preferido es "
            "Visual Studio Code."
        ),
        source_type="test",
        sensitivity=sensitivity,
        confirmation_status=(
            "confirmed"
            if sensitivity == "sensitive"
            else "not_required"
        ),
        created_by="user",
    )


def test_inspects_visible_standard_memory(
    memory_database,
) -> None:
    created = create_test_memory()

    result = memory_inspect._collect_memory(
        {
            "memory_id": created["memory_id"],
        }
    )

    assert result["found"] is True
    assert result["memory_id"] == (
        created["memory_id"]
    )
    assert result["memory"] is not None
    assert result["memory"]["content"] == (
        "El editor preferido es "
        "Visual Studio Code."
    )
    assert (
        result["memory"]["sensitivity"]
        == "standard"
    )
    assert (
        result["memory"]["scope_type"]
        == "personal"
    )
    assert (
        result["memory"]["project_id"]
        is None
    )


def test_hides_sensitive_memory(
    memory_database,
) -> None:
    created = create_test_memory(
        sensitivity="sensitive"
    )

    result = memory_inspect._collect_memory(
        {
            "memory_id": created["memory_id"],
        }
    )

    assert result["found"] is False
    assert result["memory"] is None


def test_reports_unknown_memory_as_not_found(
    memory_database,
) -> None:
    result = memory_inspect._collect_memory(
        {
            "memory_id": "missing-memory",
        }
    )

    assert result["found"] is False
    assert result["memory"] is None


@pytest.mark.parametrize(
    "arguments",
    (
        {},
        {"unexpected": True},
        {
            "memory_id": "memory",
            "unexpected": True,
        },
        {"memory_id": None},
        {"memory_id": " "},
        {"memory_id": "x" * 129},
    ),
)
def test_rejects_invalid_inspection_arguments(
    memory_database,
    arguments,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            memory_inspect
            .execute_memory_inspect(
                arguments
            )
        )


def test_verifier_accepts_consistent_inspection(
    memory_database,
) -> None:
    created = create_test_memory()
    arguments = {
        "memory_id": created["memory_id"],
    }

    output = asyncio.run(
        memory_inspect.execute_memory_inspect(
            arguments
        )
    )

    verification = asyncio.run(
        memory_inspect.verify_memory_inspect(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "observed_found"
        ]
        is True
    )


def test_verifier_accepts_hidden_memory(
    memory_database,
) -> None:
    created = create_test_memory(
        sensitivity="sensitive"
    )
    arguments = {
        "memory_id": created["memory_id"],
    }

    output = asyncio.run(
        memory_inspect.execute_memory_inspect(
            arguments
        )
    )

    verification = asyncio.run(
        memory_inspect.verify_memory_inspect(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert output["found"] is False
    assert output["memory"] is None


def test_verifier_rejects_changed_or_stale_memory(
    memory_database,
) -> None:
    created = create_test_memory()
    arguments = {
        "memory_id": created["memory_id"],
    }

    output = asyncio.run(
        memory_inspect.execute_memory_inspect(
            arguments
        )
    )

    output["checked_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE memory_versions
            SET content = ?
            WHERE memory_id = ?
              AND version_number = 1
            """,
            (
                "Contenido modificado después "
                "de la inspección.",
                created["memory_id"],
            ),
        )

    verification = asyncio.run(
        memory_inspect.verify_memory_inspect(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La inspección de la memoria no "
        "corresponde a una observación reciente."
        in verification.evidence["issues"]
    )
    assert (
        "La memoria reportada cambió o no "
        "coincide con la segunda observación."
        in verification.evidence["issues"]
    )