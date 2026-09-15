import asyncio

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from app.config import AuthorizedFileRoot
from app.tools import (
    file_metadata,
    file_paths,
)

from app.tools.builtin import (
    FILE_METADATA_TOOL_NAME,
    register_builtin_tools,
)
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)

def configure_root(
    monkeypatch,
    root_path,
) -> None:
    monkeypatch.setattr(
        file_paths,
        "AUTHORIZED_FILE_ROOTS",
        (
            AuthorizedFileRoot(
                root_id="desktop",
                display_name="Escritorio",
                path=root_path,
            ),
        ),
    )

def test_file_metadata_is_registered() -> None:
    register_builtin_tools()

    assert (
        FILE_METADATA_TOOL_NAME
        == "files.inspect_metadata"
    )

    assert (
        tool_executor_registry.get(
            FILE_METADATA_TOOL_NAME
        )
        is file_metadata.execute_file_metadata
    )

    assert (
        tool_verifier_registry.get(
            FILE_METADATA_TOOL_NAME
        )
        is file_metadata.verify_file_metadata
    )

def test_collects_nested_file_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    nested_path = tmp_path / "nara"
    nested_path.mkdir()

    file_path = nested_path / "README.MD"
    file_path.write_text(
        "NARA",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    result = (
        file_metadata._collect_file_metadata(
            {
                "root_id": "desktop",
                "relative_path": (
                    r"nara\README.MD"
                ),
            }
        )
    )

    assert result["root_id"] == "desktop"
    assert (
        result["root_display_name"]
        == "Escritorio"
    )
    assert (
        result["relative_path"]
        == "nara/README.MD"
    )
    assert result["name"] == "README.MD"
    assert result["kind"] == "file"
    assert result["size_bytes"] == 4
    assert result["extension"] == ".MD"
    assert "content" not in result
    assert "resolved_path" not in result


def test_collects_directory_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    directory = tmp_path / "Documentos"
    directory.mkdir()

    configure_root(monkeypatch, tmp_path)

    result = (
        file_metadata._collect_file_metadata(
            {
                "root_id": "desktop",
                "relative_path": "Documentos",
            }
        )
    )

    assert result["name"] == "Documentos"
    assert result["kind"] == "directory"
    assert result["size_bytes"] is None
    assert result["extension"] is None


def test_collects_authorized_root_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    result = (
        file_metadata._collect_file_metadata(
            {
                "root_id": "desktop",
                "relative_path": ".",
            }
        )
    )

    assert result["relative_path"] == "."
    assert result["name"] == tmp_path.name
    assert result["kind"] == "directory"
    assert result["size_bytes"] is None


def test_rejects_missing_path(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        FileNotFoundError,
        match="ruta solicitada no existe",
    ):
        file_metadata._collect_file_metadata(
            {
                "root_id": "desktop",
                "relative_path": (
                    "documento-inexistente.txt"
                ),
            }
        )


def test_verifies_consistent_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = {
        "root_id": "desktop",
        "relative_path": "informe.txt",
    }

    output = (
        file_metadata._collect_file_metadata(
            arguments
        )
    )

    verification = asyncio.run(
        file_metadata.verify_file_metadata(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_rejects_tampered_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = {
        "root_id": "desktop",
        "relative_path": "informe.txt",
    }

    output = (
        file_metadata._collect_file_metadata(
            arguments
        )
    )

    output["size_bytes"] = 999999

    verification = asyncio.run(
        file_metadata.verify_file_metadata(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert verification.evidence["issues"]


def test_rejects_stale_metadata(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = {
        "root_id": "desktop",
        "relative_path": "informe.txt",
    }

    output = (
        file_metadata._collect_file_metadata(
            arguments
        )
    )

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=2)
    ).isoformat()

    verification = asyncio.run(
        file_metadata.verify_file_metadata(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert any(
        "captura reciente" in issue
        for issue in verification.evidence[
            "issues"
        ]
    )