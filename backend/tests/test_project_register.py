import asyncio

import pytest

from app import database

from app.config import AuthorizedFileRoot

from app.tools import (
    file_paths,
    project_register,
)

from app.tools.builtin import (
    PROJECT_REGISTER_TOOL_NAME,
    register_builtin_tools,
)

from app.tools.contracts import (
    ConfirmationMode,
    ToolCallProposal,
    ToolRiskLevel,
)

from app.tools.registry import tool_registry

from app.tools.runtime import (
    ToolRunStatus,
    tool_executor_registry,
    tool_runtime,
    tool_verifier_registry,
)

from datetime import datetime, timezone


@pytest.fixture
def project_environment(
    tmp_path,
    monkeypatch,
):
    desktop_path = tmp_path / "Desktop"
    desktop_path.mkdir()

    data_directory = tmp_path / "data"

    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        data_directory,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        data_directory / "nara-test.db",
    )
    monkeypatch.setattr(
        file_paths,
        "AUTHORIZED_FILE_ROOTS",
        (
            AuthorizedFileRoot(
                root_id="desktop",
                display_name="Escritorio",
                path=desktop_path,
            ),
        ),
    )

    database.initialize_database()

    return desktop_path


def build_arguments(
    relative_path: str = "nara",
) -> dict:
    return {
        "name": "NARA",
        "root_id": "desktop",
        "relative_path": relative_path,
        "description": (
            "Asistente local supervisado."
        ),
    }


def test_project_register_is_registered() -> None:
    register_builtin_tools()

    assert (
        PROJECT_REGISTER_TOOL_NAME
        == "projects.register"
    )
    assert (
        tool_executor_registry.get(
            PROJECT_REGISTER_TOOL_NAME
        )
        is project_register.execute_project_register
    )
    assert (
        tool_verifier_registry.get(
            PROJECT_REGISTER_TOOL_NAME
        )
        is project_register.verify_project_register
    )

    contract = tool_registry.get(
        PROJECT_REGISTER_TOOL_NAME
    )

    properties = contract.output_schema["properties"]
    required = contract.output_schema["required"]

    assert properties["already_registered"] == {
        "type": "boolean",
    }
    assert properties["checked_at"] == {
        "type": "string",
        "minLength": 1,
    }
    assert "already_registered" in required
    assert "checked_at" in required

    assert contract is not None
    assert contract.risk_level == ToolRiskLevel.LOW
    assert (
        contract.confirmation_mode
        == ConfirmationMode.ALWAYS
    )


def test_registers_existing_directory(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    result = asyncio.run(
        project_register.execute_project_register(
            build_arguments()
        )
    )

    assert result["name"] == "NARA"
    assert result["root_id"] == "desktop"
    assert (
        result["root_display_name"]
        == "Escritorio"
    )
    assert result["relative_path"] == "nara"
    assert result["is_active"] is True
    assert result["path_verified"] is True
    assert result["already_registered"] is False
    assert isinstance(result["checked_at"], str)

    persisted = database.get_project_record(
        result["project_id"]
    )

    assert persisted is not None
    assert persisted["name"] == "NARA"
    assert persisted["root_id"] == "desktop"
    assert persisted["relative_path"] == "nara"
    assert (
        persisted["description"]
        == "Asistente local supervisado."
    )

def test_repeating_same_registration_is_idempotent(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    arguments = build_arguments()

    first_result = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    repeated_result = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    assert first_result["already_registered"] is False
    assert repeated_result["already_registered"] is True

    assert (
        repeated_result["project_id"]
        == first_result["project_id"]
    )
    assert (
        repeated_result["root_id"]
        == first_result["root_id"]
    )
    assert (
        repeated_result["relative_path"]
        == first_result["relative_path"]
    )
    assert (
        repeated_result["created_at"]
        == first_result["created_at"]
    )

    persisted = database.get_project_record(
        first_result["project_id"]
    )

    assert persisted is not None
    assert (
        persisted["project_id"]
        == repeated_result["project_id"]
    )

def test_rejects_authorized_root_as_project(
    project_environment,
) -> None:
    with pytest.raises(
        ValueError,
        match="raíz autorizada completa",
    ):
        asyncio.run(
            project_register.execute_project_register(
                build_arguments(".")
            )
        )


def test_rejects_file_instead_of_directory(
    project_environment,
) -> None:
    file_path = (
        project_environment / "nara.txt"
    )
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    with pytest.raises(
        NotADirectoryError,
        match="no corresponde a una carpeta",
    ):
        asyncio.run(
            project_register.execute_project_register(
                build_arguments("nara.txt")
            )
        )


def test_rejects_reparse_point(
    project_environment,
    monkeypatch,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    monkeypatch.setattr(
        file_paths,
        "is_reparse_point",
        lambda metadata: True,
    )

    with pytest.raises(
        PermissionError,
        match="puntos de reanálisis",
    ):
        asyncio.run(
            project_register.execute_project_register(
                build_arguments()
            )
        )


def test_rejects_duplicate_project_path(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    asyncio.run(
        project_register.execute_project_register(
            build_arguments()
        )
    )

    duplicate_arguments = build_arguments()
    duplicate_arguments["name"] = "NARA duplicado"

    with pytest.raises(ValueError):
        asyncio.run(
            project_register.execute_project_register(
                duplicate_arguments
            )
        )


def test_verifier_accepts_consistent_registration(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    arguments = build_arguments()

    output = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    verification = asyncio.run(
        project_register.verify_project_register(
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
    assert (
        verification.evidence[
            "directory_available"
        ]
        is True
    )

def test_verifier_accepts_idempotent_registration(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    arguments = build_arguments()

    asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    repeated_output = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    verification = asyncio.run(
        project_register.verify_project_register(
            arguments,
            repeated_output,
        )
    )

    assert repeated_output["already_registered"] is True
    assert verification.passed is True
    assert verification.evidence["issues"] == []
    assert (
        verification.evidence[
            "already_registered"
        ]
        is True
    )

def test_verifier_rejects_tampered_output(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    arguments = build_arguments()

    output = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )
    output["name"] = "Proyecto alterado"

    verification = asyncio.run(
        project_register.verify_project_register(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert verification.evidence["issues"]


def test_verifier_rejects_missing_directory(
    project_environment,
) -> None:
    project_path = (
        project_environment / "nara"
    )
    project_path.mkdir()

    arguments = build_arguments()

    output = asyncio.run(
        project_register.execute_project_register(
            arguments
        )
    )

    project_path.rmdir()

    verification = asyncio.run(
        project_register.verify_project_register(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert (
        verification.evidence[
            "database_record_found"
        ]
        is True
    )
    assert (
        verification.evidence[
            "directory_available"
        ]
        is False
    )
    assert verification.evidence["issues"]

def test_runtime_accepts_created_and_idempotent_registration(
    project_environment,
) -> None:
    project_path = project_environment / "nara"
    project_path.mkdir()

    register_builtin_tools()
    arguments = build_arguments()

    first_proposal = ToolCallProposal(
        tool_name=PROJECT_REGISTER_TOOL_NAME,
        arguments=arguments,
        requested_by="user",
        created_at=datetime.now(timezone.utc),
    )

    first_pending = asyncio.run(
        tool_runtime.run(first_proposal)
    )

    assert (
        first_pending.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )

    first_result = asyncio.run(
        tool_runtime.resolve_confirmation(
            first_pending.request_id,
            approved=True,
        )
    )

    assert first_result.status == ToolRunStatus.SUCCESS
    assert first_result.data is not None
    assert (
        first_result.data["already_registered"]
        is False
    )
    assert first_result.verification is not None
    assert first_result.verification.passed is True

    repeated_proposal = ToolCallProposal(
        tool_name=PROJECT_REGISTER_TOOL_NAME,
        arguments=arguments,
        requested_by="user",
        created_at=datetime.now(timezone.utc),
    )

    repeated_pending = asyncio.run(
        tool_runtime.run(repeated_proposal)
    )

    assert (
        repeated_pending.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )

    repeated_result = asyncio.run(
        tool_runtime.resolve_confirmation(
            repeated_pending.request_id,
            approved=True,
        )
    )

    assert (
        repeated_result.status
        == ToolRunStatus.SUCCESS
    )
    assert repeated_result.data is not None
    assert (
        repeated_result.data["already_registered"]
        is True
    )
    assert (
        repeated_result.data["project_id"]
        == first_result.data["project_id"]
    )
    assert repeated_result.verification is not None
    assert repeated_result.verification.passed is True

    projects = [
        project
        for project in database.list_project_records(
            active_only=False,
        )
        if (
            project["root_id"] == "desktop"
            and project["relative_path"] == "nara"
        )
    ]

    assert len(projects) == 1