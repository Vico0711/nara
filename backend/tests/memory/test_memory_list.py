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
from app.tools import memory_list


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
        tmp_path / "nara-memory-list-test.db",
    )

    database.initialize_database()


def create_test_memory(
    *,
    summary: str,
    content: str,
    memory_type: str = "semantic",
    sensitivity: str = "standard",
) -> dict:
    return create_memory_record(
        memory_type=memory_type,
        scope_type="personal",
        summary=summary,
        content=content,
        source_type="test",
        sensitivity=sensitivity,
        confirmation_status=(
            "confirmed"
            if sensitivity == "sensitive"
            else "not_required"
        ),
        created_by="user",
    )


def test_collects_empty_memory_list(
    memory_database,
) -> None:
    result = memory_list._collect_memory_list(
        {}
    )

    assert result["limit"] == 20
    assert result["memory_type"] is None
    assert result["topic"] is None
    assert result["memory_count"] == 0
    assert result["memories"] == []
    assert result["captured_at"]


def test_lists_only_visible_standard_memories(
    memory_database,
) -> None:
    visible = create_test_memory(
        summary="Preferencia de interfaz",
        content=(
            "Adrián prefiere interfaces oscuras."
        ),
    )
    create_test_memory(
        summary="Información sensible",
        content="Contenido reservado.",
        sensitivity="sensitive",
    )

    result = memory_list._collect_memory_list(
        {}
    )

    assert result["memory_count"] == 1

    summary = result["memories"][0]

    assert (
        summary["memory_id"]
        == visible["memory_id"]
    )
    assert summary["summary"] == (
        "Preferencia de interfaz"
    )
    assert summary["sensitivity"] == "standard"
    assert summary["scope_type"] == "personal"
    assert summary["project_id"] is None
    assert summary["is_active"] is True
    assert "content" not in summary


def test_filters_memories_by_type(
    memory_database,
) -> None:
    create_test_memory(
        summary="Preferencia estable",
        content="Contenido semántico.",
        memory_type="semantic",
    )
    episodic = create_test_memory(
        summary="Evento recordado",
        content="Contenido episódico.",
        memory_type="episodic",
    )

    result = memory_list._collect_memory_list(
        {
            "memory_type": "EPISODIC",
            "limit": 10,
        }
    )

    assert result["memory_type"] == "episodic"
    assert result["memory_count"] == 1
    assert (
        result["memories"][0]["memory_id"]
        == episodic["memory_id"]
    )


@pytest.mark.parametrize(
    "arguments",
    (
        {"unexpected": True},
        {"limit": True},
        {"limit": 0},
        {"limit": 51},
        {"limit": "10"},
        {"memory_type": 123},
        {"memory_type": "unknown"},
        {"topic": 123},
        {"topic": "x" * 121},
    ),
)
def test_rejects_invalid_memory_list_arguments(
    memory_database,
    arguments,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            memory_list.execute_memory_list(
                arguments
            )
        )


def test_verifier_accepts_consistent_memory_list(
    memory_database,
) -> None:
    create_test_memory(
        summary="Editor preferido",
        content=(
            "El editor preferido es "
            "Visual Studio Code."
        ),
    )

    arguments = {"limit": 10}

    output = asyncio.run(
        memory_list.execute_memory_list(
            arguments
        )
    )

    verification = asyncio.run(
        memory_list.verify_memory_list(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "observed_memory_count"
        ]
        == 1
    )


def test_verifier_rejects_changed_or_stale_list(
    memory_database,
) -> None:
    create_test_memory(
        summary="Memoria inicial",
        content="Contenido inicial.",
    )

    output = asyncio.run(
        memory_list.execute_memory_list({})
    )

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()

    create_test_memory(
        summary="Cambio posterior",
        content="Nueva memoria.",
    )

    verification = asyncio.run(
        memory_list.verify_memory_list(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El listado de memorias no corresponde "
        "a una captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "Las memorias cambiaron o no coinciden "
        "con la segunda observación."
        in verification.evidence["issues"]
    )