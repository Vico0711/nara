import asyncio

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from app.config import AuthorizedFileRoot
from app.tools import (
    file_list_directory,
    file_search,
)
from app.tools.builtin import (
    FILE_SEARCH_TOOL_NAME,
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
        file_list_directory,
        "AUTHORIZED_FILE_ROOTS",
        (
            AuthorizedFileRoot(
                root_id="desktop",
                display_name="Escritorio",
                path=root_path,
            ),
        ),
    )

def test_file_search_is_registered() -> None:
    register_builtin_tools()

    assert FILE_SEARCH_TOOL_NAME == "files.search"

    assert (
        tool_executor_registry.get(
            FILE_SEARCH_TOOL_NAME
        )
        is file_search.execute_file_search
    )

    assert (
        tool_verifier_registry.get(
            FILE_SEARCH_TOOL_NAME
        )
        is file_search.verify_file_search
    )

def test_searches_names_recursively(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    documents = tmp_path / "Documentos"
    documents.mkdir()

    (
        documents / "Informe anual.pdf"
    ).write_text(
        "contenido",
        encoding="utf-8",
    )

    (
        tmp_path / "informe-general.docx"
    ).write_text(
        "contenido",
        encoding="utf-8",
    )

    (tmp_path / "otro.txt").write_text(
        "contenido",
        encoding="utf-8",
    )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "INFORME",
        }
    )

    assert result["root_id"] == "desktop"
    assert result["query"] == "INFORME"
    assert result["returned_count"] == 2
    assert result["truncated"] is False

    assert [
        entry["relative_path"]
        for entry in result["results"]
    ] == [
        "Documentos/Informe anual.pdf",
        "informe-general.docx",
    ]


def test_search_is_accent_insensitive(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "Currículum Adrián.pdf").write_text(
        "contenido",
        encoding="utf-8",
    )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "curriculum",
        }
    )

    assert result["returned_count"] == 1
    assert (
        result["results"][0]["name"]
        == "Currículum Adrián.pdf"
    )


def test_does_not_search_file_contents(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "notas.txt").write_text(
        "Este archivo contiene la palabra confidencial.",
        encoding="utf-8",
    )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "confidencial",
        }
    )

    assert result["returned_count"] == 0
    assert result["results"] == []


def test_excludes_heavy_directories(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    node_modules = tmp_path / "node_modules"
    node_modules.mkdir()

    (
        node_modules / "reporte-privado.txt"
    ).write_text(
        "contenido",
        encoding="utf-8",
    )

    visible = tmp_path / "Documentos"
    visible.mkdir()

    (visible / "reporte-publico.txt").write_text(
        "contenido",
        encoding="utf-8",
    )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "reporte",
        }
    )

    assert [
        entry["relative_path"]
        for entry in result["results"]
    ] == [
        "Documentos/reporte-publico.txt",
    ]

    assert (
        result["excluded_directory_count"]
        == 1
    )


def test_skips_directory_resolved_outside_root(
    tmp_path,
    monkeypatch,
) -> None:
    root_path = tmp_path / "desktop"
    root_path.mkdir()

    escaped_path = root_path / "outside-link"
    escaped_path.mkdir()

    outside_path = tmp_path / "outside"
    outside_path.mkdir()

    (
        outside_path / "documento-secreto.txt"
    ).write_text(
        "contenido",
        encoding="utf-8",
    )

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

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "secreto",
        }
    )

    assert result["results"] == []
    assert (
        result["skipped_boundary_count"]
        == 1
    )


@pytest.mark.parametrize(
    "query",
    (
        "",
        "a",
        "informe\nsecreto",
    ),
)
def test_rejects_invalid_query(
    tmp_path,
    monkeypatch,
    query,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(ValueError):
        file_search._collect_file_search(
            {
                "root_id": "desktop",
                "query": query,
            }
        )


def test_rejects_unexpected_arguments(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        ValueError,
        match="únicamente",
    ):
        file_search._collect_file_search(
            {
                "root_id": "desktop",
                "query": "informe",
                "relative_path": ".",
            }
        )


def test_limits_search_results(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    monkeypatch.setattr(
        file_search,
        "MAX_SEARCH_RESULTS",
        2,
    )

    for name in (
        "informe-a.txt",
        "informe-b.txt",
        "informe-c.txt",
    ):
        (tmp_path / name).write_text(
            "contenido",
            encoding="utf-8",
        )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "informe",
        }
    )

    assert result["returned_count"] == 2
    assert result["result_limit_reached"] is True
    assert result["truncated"] is True


def test_limits_visited_entries(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    monkeypatch.setattr(
        file_search,
        "MAX_VISITED_ENTRIES",
        2,
    )

    for name in (
        "a.txt",
        "b.txt",
        "c.txt",
    ):
        (tmp_path / name).write_text(
            "contenido",
            encoding="utf-8",
        )

    result = file_search._collect_file_search(
        {
            "root_id": "desktop",
            "query": "informe",
        }
    )

    assert result["visited_entry_count"] == 2
    assert result["visit_limit_reached"] is True
    assert result["truncated"] is True


def test_verifies_consistent_search(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "informe.txt").write_text(
        "contenido",
        encoding="utf-8",
    )

    arguments = {
        "root_id": "desktop",
        "query": "informe",
    }

    output = file_search._collect_file_search(
        arguments
    )

    verification = asyncio.run(
        file_search.verify_file_search(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_rejects_tampered_search(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    (tmp_path / "informe.txt").write_text(
        "contenido",
        encoding="utf-8",
    )

    arguments = {
        "root_id": "desktop",
        "query": "informe",
    }

    output = file_search._collect_file_search(
        arguments
    )

    output["results"][0][
        "relative_path"
    ] = "documento-inventado.txt"

    verification = asyncio.run(
        file_search.verify_file_search(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert verification.evidence["issues"]


def test_rejects_stale_search(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    arguments = {
        "root_id": "desktop",
        "query": "informe",
    }

    output = file_search._collect_file_search(
        arguments
    )

    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=2)
    ).isoformat()

    verification = asyncio.run(
        file_search.verify_file_search(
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