from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest

from app import database
from app.memory.context import (
    create_contextual_memory_record,
    get_contextual_memory_record,
    list_contextual_memory_records,
)
from app.memory.store import create_memory_record


@pytest.fixture
def isolated_memory_database(
    tmp_path,
    monkeypatch,
) -> Iterator[None]:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-memory-context-test.db",
    )

    database.initialize_database()

    yield


def create_test_project(
    *,
    name: str,
    relative_path: str,
) -> dict[str, Any]:
    return database.create_project_record(
        name=name,
        root_id="desktop",
        relative_path=relative_path,
    )


def test_creates_memory_using_context_scope(
    isolated_memory_database,
) -> None:
    project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    project_memory = (
        create_contextual_memory_record(
            memory_type="episodic",
            scope_type="project",
            project_context_id=(
                project["project_id"]
            ),
            summary="Avance del proyecto",
            content=(
                "Se completó la separación "
                "contextual de memoria."
            ),
            source_type="development_session",
        )
    )

    personal_memory = (
        create_contextual_memory_record(
            memory_type="semantic",
            scope_type="personal",
            project_context_id=(
                project["project_id"]
            ),
            summary="Preferencia personal",
            content="Contenido personal.",
            source_type="conversation",
        )
    )

    assert project_memory["project_id"] == (
        project["project_id"]
    )
    assert (
        project_memory["scope_type"]
        == "project"
    )

    assert personal_memory["project_id"] is None
    assert (
        personal_memory["scope_type"]
        == "personal"
    )

    with pytest.raises(
        ValueError,
        match="contexto de proyecto",
    ):
        create_contextual_memory_record(
            memory_type="episodic",
            scope_type="project",
            summary="Memoria sin contexto",
            content="No debe guardarse.",
            source_type="test",
        )


def test_context_without_project_hides_project_memories(
    isolated_memory_database,
) -> None:
    project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    global_memory = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento global",
        content="Contenido global.",
        source_type="system",
        created_by="system",
    )

    personal_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria personal",
        content="Contenido personal.",
        source_type="conversation",
    )

    project_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Memoria de NARA",
        content="Contenido del proyecto.",
        source_type="development_session",
    )

    visible_memories = (
        list_contextual_memory_records()
    )

    assert {
        memory["memory_id"]
        for memory in visible_memories
    } == {
        global_memory["memory_id"],
        personal_memory["memory_id"],
    }

    assert (
        get_contextual_memory_record(
            project_memory["memory_id"]
        )
        is None
    )


def test_project_context_exposes_only_its_project(
    isolated_memory_database,
) -> None:
    nara_project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    finance_project = create_test_project(
        name="Finanzas",
        relative_path="finanzas",
    )

    global_memory = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento global",
        content="Contenido global.",
        source_type="system",
        created_by="system",
    )

    personal_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Memoria personal",
        content="Contenido personal.",
        source_type="conversation",
    )

    nara_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=nara_project["project_id"],
        summary="Evento de NARA",
        content="Contenido de NARA.",
        source_type="development_session",
    )

    finance_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=finance_project["project_id"],
        summary="Evento de Finanzas",
        content="Contenido de Finanzas.",
        source_type="development_session",
    )

    visible_memories = (
        list_contextual_memory_records(
            project_context_id=(
                nara_project["project_id"]
            )
        )
    )

    visible_ids = {
        memory["memory_id"]
        for memory in visible_memories
    }

    assert visible_ids == {
        global_memory["memory_id"],
        personal_memory["memory_id"],
        nara_memory["memory_id"],
    }

    assert (
        finance_memory["memory_id"]
        not in visible_ids
    )


def test_direct_lookup_hides_other_project(
    isolated_memory_database,
) -> None:
    first_project = create_test_project(
        name="Primer proyecto",
        relative_path="primero",
    )

    second_project = create_test_project(
        name="Segundo proyecto",
        relative_path="segundo",
    )

    second_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=second_project["project_id"],
        summary="Memoria del segundo proyecto",
        content="Contenido aislado.",
        source_type="test",
    )

    hidden_result = get_contextual_memory_record(
        second_memory["memory_id"],
        project_context_id=(
            first_project["project_id"]
        ),
    )

    visible_result = get_contextual_memory_record(
        second_memory["memory_id"],
        project_context_id=(
            second_project["project_id"]
        ),
    )

    assert hidden_result is None
    assert visible_result == second_memory


def test_rejects_invalid_project_context(
    isolated_memory_database,
) -> None:
    inactive_project = create_test_project(
        name="Proyecto inactivo",
        relative_path="inactivo",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE projects
            SET is_active = 0
            WHERE project_id = ?
            """,
            (inactive_project["project_id"],),
        )

    with pytest.raises(
        ValueError,
        match="no existe o no está activo",
    ):
        list_contextual_memory_records(
            project_context_id=str(uuid4())
        )

    with pytest.raises(
        ValueError,
        match="no existe o no está activo",
    ):
        list_contextual_memory_records(
            project_context_id=(
                inactive_project["project_id"]
            )
        )


def test_contextual_listing_preserves_filters_and_limit(
    isolated_memory_database,
) -> None:
    project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    personal_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia",
        content="Contenido personal.",
        source_type="conversation",
        topic="Arquitectura",
    )

    create_memory_record(
        memory_type="episodic",
        scope_type="global",
        summary="Evento global",
        content="Contenido global.",
        source_type="system",
        topic="Arquitectura",
        created_by="system",
    )

    project_memory = create_memory_record(
        memory_type="semantic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Decisión del proyecto",
        content="Contenido del proyecto.",
        source_type="development_session",
        topic="Arquitectura",
    )

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE memories
            SET updated_at = ?
            WHERE memory_id = ?
            """,
            (
                "2026-09-29T20:00:00+00:00",
                personal_memory["memory_id"],
            ),
        )

        connection.execute(
            """
            UPDATE memories
            SET updated_at = ?
            WHERE memory_id = ?
            """,
            (
                "2026-09-29T21:00:00+00:00",
                project_memory["memory_id"],
            ),
        )

    semantic_memories = (
        list_contextual_memory_records(
            project_context_id=(
                project["project_id"]
            ),
            memory_type="semantic",
            topic="arquitectura",
        )
    )

    assert [
        memory["memory_id"]
        for memory in semantic_memories
    ] == [
        project_memory["memory_id"],
        personal_memory["memory_id"],
    ]

    limited_memories = (
        list_contextual_memory_records(
            project_context_id=(
                project["project_id"]
            ),
            memory_type="semantic",
            topic="arquitectura",
            limit=1,
        )
    )

    assert len(limited_memories) == 1
    assert (
        limited_memories[0]["memory_id"]
        == project_memory["memory_id"]
    )