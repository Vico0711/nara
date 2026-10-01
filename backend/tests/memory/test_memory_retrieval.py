from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from app import database
from app.memory.lifecycle import (
    deactivate_memory_record,
)
from app.memory.retrieval import (
    retrieve_relevant_memories,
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
        tmp_path / "nara-memory-retrieval-test.db",
    )

    database.initialize_database()

    yield


def test_ranks_summary_match_above_content_match(
    isolated_memory_database,
) -> None:
    summary_match = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Arquitectura de memoria de NARA",
        content="Decisión técnica general.",
        source_type="development_session",
        confidence=1.0,
    )

    content_match = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Decisión técnica",
        content=(
            "Se definió la arquitectura de memoria "
            "de NARA."
        ),
        source_type="development_session",
        confidence=1.0,
    )

    results = retrieve_relevant_memories(
        "arquitectura memoria",
    )

    assert [
        result["memory"]["memory_id"]
        for result in results
    ] == [
        summary_match["memory_id"],
        content_match["memory_id"],
    ]

    assert (
        results[0]["relevance_score"]
        > results[1]["relevance_score"]
    )


def test_normalizes_accents_case_and_word_variants(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary=(
            "Configuración de aplicaciones "
            "autorizadas"
        ),
        content="Contenido técnico.",
        source_type="development_session",
        topic="Aplicaciones",
    )

    results = retrieve_relevant_memories(
        "CONFIGURACION aplicacion",
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )

    assert results[0]["matched_terms"] == [
        "aplicacion",
        "configuracion",
    ]


def test_retrieval_respects_project_context(
    isolated_memory_database,
) -> None:
    first_project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    second_project = database.create_project_record(
        name="Finanzas",
        root_id="desktop",
        relative_path="finanzas",
    )

    first_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=first_project["project_id"],
        summary="Prueba de recuperación",
        content="Evento perteneciente a NARA.",
        source_type="development_session",
    )

    second_memory = create_memory_record(
        memory_type="episodic",
        scope_type="project",
        project_id=second_project["project_id"],
        summary="Prueba de recuperación",
        content="Evento perteneciente a Finanzas.",
        source_type="development_session",
    )

    results = retrieve_relevant_memories(
        "prueba recuperación",
        project_context_id=(
            first_project["project_id"]
        ),
    )

    result_ids = {
        result["memory"]["memory_id"]
        for result in results
    }

    assert first_memory["memory_id"] in result_ids
    assert second_memory["memory_id"] not in (
        result_ids
    )


def test_excludes_unavailable_and_procedural_memories(
    isolated_memory_database,
) -> None:
    visible_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de interfaz",
        content="Interfaz oscura.",
        source_type="conversation",
    )

    procedural_memory = create_memory_record(
        memory_type="procedural",
        scope_type="global",
        summary="Procedimiento de interfaz",
        content="Interfaz oscura.",
        source_type="system",
        created_by="system",
    )

    inactive_memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Interfaz inactiva",
        content="Interfaz eliminada.",
        source_type="conversation",
    )

    expired_memory = create_memory_record(
        memory_type="episodic",
        scope_type="personal",
        summary="Evento de interfaz",
        content="Interfaz temporal.",
        source_type="conversation",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=1)
        ),
    )

    deactivate_memory_record(
        inactive_memory["memory_id"],
        reason="Eliminación de prueba.",
    )

    expired_at = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute(
            """
            UPDATE memories
            SET expires_at = ?
            WHERE memory_id = ?
            """,
            (
                expired_at,
                expired_memory["memory_id"],
            ),
        )

    results = retrieve_relevant_memories(
        "interfaz",
    )

    assert [
        result["memory"]["memory_id"]
        for result in results
    ] == [
        visible_memory["memory_id"]
    ]

    excluded_ids = {
        procedural_memory["memory_id"],
        inactive_memory["memory_id"],
        expired_memory["memory_id"],
    }

    assert not (
        {
            result["memory"]["memory_id"]
            for result in results
        }
        & excluded_ids
    )


def test_filters_by_minimum_confidence(
    isolated_memory_database,
) -> None:
    high_confidence = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de editor",
        content="Visual Studio Code.",
        source_type="conversation",
        confidence=0.9,
    )

    create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de editor",
        content="Editor alternativo.",
        source_type="inference",
        confidence=0.4,
    )

    results = retrieve_relevant_memories(
        "preferencia editor",
        minimum_confidence=0.8,
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == high_confidence["memory_id"]
    )


@pytest.mark.parametrize(
    "arguments",
    (
        {
            "query": "",
        },
        {
            "query": "de la y",
        },
        {
            "query": "x" * 501,
        },
        {
            "query": "memoria",
            "limit": 0,
        },
        {
            "query": "memoria",
            "limit": 21,
        },
        {
            "query": "memoria",
            "limit": True,
        },
        {
            "query": "memoria",
            "minimum_confidence": -0.1,
        },
        {
            "query": "memoria",
            "minimum_confidence": 1.1,
        },
        {
            "query": "memoria",
            "minimum_confidence": True,
        },
        {
            "query": "memoria",
            "memory_types": (),
        },
        {
            "query": "memoria",
            "memory_types": ("procedural",),
        },
    ),
)
def test_retrieval_validates_arguments(
    isolated_memory_database,
    arguments: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        retrieve_relevant_memories(**arguments)