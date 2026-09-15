import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.config import AuthorizedFileRoot
from app.tools import (
    file_list_directory,
    file_paths,
)

from app.tools.builtin import (
    FILE_LIST_DIRECTORY_TOOL_NAME,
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

def test_file_list_directory_is_registered(
) -> None:
    register_builtin_tools()

    assert (
        FILE_LIST_DIRECTORY_TOOL_NAME
        == "files.list_directory"
    )
    assert (
        tool_executor_registry.get(
            FILE_LIST_DIRECTORY_TOOL_NAME
        )
        is file_list_directory
        .execute_file_list_directory
    )
    assert (
        tool_verifier_registry.get(
            FILE_LIST_DIRECTORY_TOOL_NAME
        )
        is file_list_directory
        .verify_file_list_directory
    )

def test_lists_directory_deterministically(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "zeta.txt").write_text(
        "contenido",
        encoding="utf-8",
    )
    (tmp_path / "Alfa").mkdir()
    (tmp_path / "beta.txt").write_text(
        "más contenido",
        encoding="utf-8",
    )

    result = (
        file_list_directory
        ._collect_directory_listing(
            {
                "root_id": "desktop",
                "relative_path": ".",
            }
        )
    )

    assert result["root_id"] == "desktop"
    assert result["relative_path"] == "."
    assert result["entry_count"] == 3
    assert result["returned_count"] == 3
    assert result["truncated"] is False
    assert [
        entry["name"]
        for entry in result["entries"]
    ] == [
        "Alfa",
        "beta.txt",
        "zeta.txt",
    ]
    assert result["entries"][0]["kind"] == (
        "directory"
    )
    assert result["entries"][1]["kind"] == "file"
    assert "path" not in result["entries"][1]


def test_accepts_nested_relative_directory(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    nested = tmp_path / "nara" / "backend"
    nested.mkdir(parents=True)
    (nested / "main.py").write_text(
        "print('NARA')",
        encoding="utf-8",
    )

    result = (
        file_list_directory
        ._collect_directory_listing(
            {
                "root_id": "desktop",
                "relative_path": (
                    r"nara\backend"
                ),
            }
        )
    )

    assert (
        result["relative_path"]
        == "nara/backend"
    )
    assert result["entries"][0]["name"] == (
        "main.py"
    )


def test_rejects_parent_directory_escape(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        PermissionError,
        match="salir de la raíz",
    ):
        (
            file_list_directory
            ._collect_directory_listing(
                {
                    "root_id": "desktop",
                    "relative_path": "../Documents",
                }
            )
        )


def test_rejects_absolute_path(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        PermissionError,
        match="rutas relativas",
    ):
        (
            file_list_directory
            ._collect_directory_listing(
                {
                    "root_id": "desktop",
                    "relative_path": (
                        r"C:\Windows"
                    ),
                }
            )
        )


def test_rejects_file_as_directory(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    file_path = tmp_path / "document.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    with pytest.raises(
        NotADirectoryError,
        match="no corresponde a una carpeta",
    ):
        (
            file_list_directory
            ._collect_directory_listing(
                {
                    "root_id": "desktop",
                    "relative_path": "document.txt",
                }
            )
        )


def test_rejects_resolved_path_escape(
    tmp_path,
    monkeypatch,
) -> None:
    root_path = tmp_path / "desktop"
    root_path.mkdir()

    outside_path = tmp_path / "outside"
    outside_path.mkdir()

    escaped_path = root_path / "outside-link"
    resolved_outside = outside_path.resolve()
    original_resolve = type(root_path).resolve

    def fake_resolve(
        self,
        strict: bool = False,
    ):
        if self == escaped_path:
            return resolved_outside

        return original_resolve(
            self,
            strict=strict,
        )

    configure_root(monkeypatch, root_path)

    monkeypatch.setattr(
        type(root_path),
        "resolve",
        fake_resolve,
    )

    with pytest.raises(
        PermissionError,
        match="fuera de la raíz",
    ):
        (
            file_list_directory
            ._collect_directory_listing(
                {
                    "root_id": "desktop",
                    "relative_path": "outside-link",
                }
            )
        )


def test_limits_large_directory_listing(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)
    monkeypatch.setattr(
        file_list_directory,
        "MAX_DIRECTORY_ENTRIES",
        2,
    )

    for name in (
        "a.txt",
        "b.txt",
        "c.txt",
    ):
        (tmp_path / name).write_text(
            name,
            encoding="utf-8",
        )

    result = (
        file_list_directory
        ._collect_directory_listing(
            {
                "root_id": "desktop",
                "relative_path": ".",
            }
        )
    )

    assert result["entry_count"] == 3
    assert result["returned_count"] == 2
    assert result["truncated"] is True
    assert [
        entry["name"]
        for entry in result["entries"]
    ] == [
        "a.txt",
        "b.txt",
    ]


def test_verifies_consistent_listing(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "notes.txt").write_text(
        "NARA",
        encoding="utf-8",
    )

    output = (
        file_list_directory
        ._collect_directory_listing(
            {
                "root_id": "desktop",
                "relative_path": ".",
            }
        )
    )

    verification = asyncio.run(
        file_list_directory
        .verify_file_list_directory(
            {
                "root_id": "desktop",
                "relative_path": ".",
            },
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_tampered_or_stale_listing(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "notes.txt").write_text(
        "NARA",
        encoding="utf-8",
    )

    output = (
        file_list_directory
        ._collect_directory_listing(
            {
                "root_id": "desktop",
                "relative_path": ".",
            }
        )
    )

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()
    output["entries"][0]["name"] = "altered.txt"

    verification = asyncio.run(
        file_list_directory
        .verify_file_list_directory(
            {
                "root_id": "desktop",
                "relative_path": ".",
            },
            output,
        )
    )

    assert verification.passed is False
    assert (
        "El listado no corresponde a una captura reciente."
        in verification.evidence["issues"]
    )
    assert (
        "Los elementos listados no coinciden con "
        "la carpeta autorizada."
        in verification.evidence["issues"]
    )