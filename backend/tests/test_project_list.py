import asyncio
import pytest

from datetime import datetime, timedelta, timezone

from app.tools import project_list
from app.tools.builtin import register_builtin_tools
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "projects.list"


def build_project(
    *,
    project_id: str = (
        "11111111-1111-4111-8111-111111111111"
    ),
    name: str = "NARA",
    relative_path: str = "nara",
) -> dict:
    return {
        "project_id": project_id,
        "name": name,
        "root_id": "desktop",
        "relative_path": relative_path,
        "description": "Asistente local.",
        "is_active": True,
        "created_at": (
            "2026-09-17T00:00:00+00:00"
        ),
        "updated_at": (
            "2026-09-17T00:00:00+00:00"
        ),
    }


def test_project_list_is_registered() -> None:
    register_builtin_tools()

    assert (
        tool_executor_registry.get(TOOL_NAME)
        is project_list.execute_project_list
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is project_list.verify_project_list
    )


def test_collects_empty_project_list(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        project_list,
        "_read_active_projects",
        lambda: [],
    )

    result = project_list._collect_project_list()

    assert result["project_count"] == 0
    assert result["projects"] == []
    assert result["captured_at"]


def test_collects_active_projects(
    monkeypatch,
) -> None:
    projects = [
        build_project(),
        build_project(
            project_id=(
                "22222222-2222-4222-8222-222222222222"
            ),
            name="Finanzas",
            relative_path="finanzas-app",
        ),
    ]

    monkeypatch.setattr(
        project_list,
        "_read_active_projects",
        lambda: projects,
    )

    result = project_list._collect_project_list()

    assert result["project_count"] == 2
    assert result["projects"] == projects

def test_rejects_unexpected_arguments() -> None:
    with pytest.raises(ValueError):
        asyncio.run(
            project_list.execute_project_list(
                {"unexpected": True}
            )
        )

def test_verifier_accepts_consistent_project_list(
    monkeypatch,
) -> None:
    projects = [build_project()]

    monkeypatch.setattr(
        project_list,
        "_read_active_projects",
        lambda: projects,
    )

    output = project_list._collect_project_list()

    verification = asyncio.run(
        project_list.verify_project_list(
            {},
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "observed_project_count"
        ]
        == 1
    )


def test_verifier_rejects_changed_or_stale_list(
    monkeypatch,
) -> None:
    projects = [build_project()]

    monkeypatch.setattr(
        project_list,
        "_read_active_projects",
        lambda: projects,
    )

    output = project_list._collect_project_list()
    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()

    monkeypatch.setattr(
        project_list,
        "_read_active_projects",
        lambda: [],
    )

    verification = asyncio.run(
        project_list.verify_project_list(
            {},
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El listado de proyectos no corresponde "
        "a una captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "Los proyectos registrados cambiaron "
        "o no coinciden con la verificación."
        in verification.evidence["issues"]
    )