from collections.abc import Iterator
from typing import Any

import pytest

from app import database
from app.memory.context import (
    correct_contextual_memory_record,
    deactivate_contextual_memory_record,
    get_contextual_memory_record,
    list_contextual_memory_lifecycle_events,
    list_contextual_memory_versions,
    restore_contextual_memory_record,
)
from app.memory.errors import MemoryNotFoundError
from app.memory.lifecycle import (
    list_memory_lifecycle_events,
)
from app.memory.revisions import list_memory_versions
from app.memory.store import (
    create_memory_record,
    get_memory_record,
)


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
        tmp_path / "nara-context-mutations-test.db",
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


def test_corrects_visible_project_memory(
    isolated_memory_database,
) -> None:
    project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    memory = create_memory_record(
        memory_type="semantic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Decisión inicial",
        content="Contenido inicial.",
        source_type="development_session",
    )

    corrected = correct_contextual_memory_record(
        memory["memory_id"],
        project_context_id=project["project_id"],
        summary="Decisión corregida",
        reason="Se corrigió la decisión técnica.",
        created_by="user",
    )

    versions = list_contextual_memory_versions(
        memory["memory_id"],
        project_context_id=project["project_id"],
    )

    assert corrected["current_version"] == 2
    assert corrected["summary"] == (
        "Decisión corregida"
    )

    assert [
        version["version_number"]
        for version in versions
    ] == [2, 1]


def test_blocks_cross_project_correction_and_history(
    isolated_memory_database,
) -> None:
    first_project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    second_project = create_test_project(
        name="Finanzas",
        relative_path="finanzas",
    )

    memory = create_memory_record(
        memory_type="semantic",
        scope_type="project",
        project_id=first_project["project_id"],
        summary="Decisión de NARA",
        content="Contenido privado de NARA.",
        source_type="development_session",
    )

    with pytest.raises(MemoryNotFoundError):
        correct_contextual_memory_record(
            memory["memory_id"],
            project_context_id=(
                second_project["project_id"]
            ),
            summary="Cambio no autorizado",
            reason="No debe ejecutarse.",
        )

    with pytest.raises(MemoryNotFoundError):
        list_contextual_memory_versions(
            memory["memory_id"],
            project_context_id=(
                second_project["project_id"]
            ),
        )

    versions = list_memory_versions(
        memory["memory_id"]
    )

    assert len(versions) == 1
    assert versions[0]["summary"] == (
        "Decisión de NARA"
    )


def test_deactivates_and_restores_visible_memory(
    isolated_memory_database,
) -> None:
    project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=project["project_id"],
        summary="Evento del proyecto",
        content="Contenido del evento.",
        source_type="development_session",
    )

    deactivated = (
        deactivate_contextual_memory_record(
            memory["memory_id"],
            project_context_id=(
                project["project_id"]
            ),
            reason="El usuario eliminó el recuerdo.",
        )
    )

    assert deactivated["is_active"] is False

    assert (
        get_contextual_memory_record(
            memory["memory_id"],
            project_context_id=(
                project["project_id"]
            ),
        )
        is None
    )

    restored = restore_contextual_memory_record(
        memory["memory_id"],
        project_context_id=project["project_id"],
        reason="El usuario revirtió la eliminación.",
    )

    assert restored["is_active"] is True

    events = (
        list_contextual_memory_lifecycle_events(
            memory["memory_id"],
            project_context_id=(
                project["project_id"]
            ),
        )
    )

    assert [
        event["event_type"]
        for event in events
    ] == [
        "restored",
        "deactivated",
    ]


def test_blocks_cross_project_lifecycle_access(
    isolated_memory_database,
) -> None:
    first_project = create_test_project(
        name="NARA",
        relative_path="nara",
    )

    second_project = create_test_project(
        name="Finanzas",
        relative_path="finanzas",
    )

    memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=first_project["project_id"],
        summary="Evento de NARA",
        content="Contenido aislado.",
        source_type="development_session",
    )

    with pytest.raises(MemoryNotFoundError):
        deactivate_contextual_memory_record(
            memory["memory_id"],
            project_context_id=(
                second_project["project_id"]
            ),
            reason="No debe eliminarse.",
        )

    with pytest.raises(MemoryNotFoundError):
        deactivate_contextual_memory_record(
            memory["memory_id"],
            reason="No existe contexto de proyecto.",
        )

    with pytest.raises(MemoryNotFoundError):
        list_contextual_memory_lifecycle_events(
            memory["memory_id"],
            project_context_id=(
                second_project["project_id"]
            ),
        )

    recovered = get_memory_record(
        memory["memory_id"]
    )

    assert recovered is not None
    assert recovered["is_active"] is True
    assert list_memory_lifecycle_events(
        memory["memory_id"]
    ) == []


def test_allows_non_project_memory_without_context(
    isolated_memory_database,
) -> None:
    personal_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia personal",
        content="Contenido inicial.",
        source_type="conversation",
    )

    global_memory = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento general",
        content="Contenido procedimental.",
        source_type="system",
        created_by="system",
    )

    corrected = correct_contextual_memory_record(
        personal_memory["memory_id"],
        content="Contenido corregido.",
        reason="Corrección personal.",
    )

    deactivated = (
        deactivate_contextual_memory_record(
            global_memory["memory_id"],
            reason="Procedimiento retirado.",
            created_by="system",
        )
    )

    assert corrected["current_version"] == 2
    assert corrected["content"] == (
        "Contenido corregido."
    )

    assert deactivated["is_active"] is False

    assert (
        get_contextual_memory_record(
            global_memory["memory_id"]
        )
        is None
    )