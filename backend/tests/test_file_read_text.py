import asyncio

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from app.config import AuthorizedFileRoot
from app.tools import (
    file_paths,
    file_read_text,
)
from app.tools.builtin import (
    FILE_READ_TEXT_TOOL_NAME,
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

def test_file_read_text_is_registered(
) -> None:
    register_builtin_tools()

    assert (
        FILE_READ_TEXT_TOOL_NAME
        == "files.read_text"
    )

    assert (
        tool_executor_registry.get(
            FILE_READ_TEXT_TOOL_NAME
        )
        is file_read_text.execute_file_read_text
    )

    assert (
        tool_verifier_registry.get(
            FILE_READ_TEXT_TOOL_NAME
        )
        is file_read_text.verify_file_read_text
    )

def build_arguments(
    relative_path: str,
) -> dict[str, str]:
    return {
        "root_id": "desktop",
        "relative_path": relative_path,
    }


def test_reads_nested_utf8_text(
    tmp_path,
    monkeypatch,
) -> None:
    nested_path = tmp_path / "nara"
    nested_path.mkdir()

    file_path = nested_path / "README.md"
    file_path.write_bytes(
        b"NARA\nAsistente local."
    )

    configure_root(monkeypatch, tmp_path)

    result = (
        file_read_text._collect_file_text(
            build_arguments(
                r"nara\README.md"
            )
        )
    )

    assert result["root_id"] == "desktop"
    assert (
        result["root_display_name"]
        == "Escritorio"
    )
    assert (
        result["relative_path"]
        == "nara/README.md"
    )
    assert result["name"] == "README.md"
    assert result["extension"] == ".md"
    assert result["encoding"] == "utf-8"
    assert (
        result["content"]
        == "NARA\nAsistente local."
    )
    assert result["returned_characters"] == 21
    assert result["total_characters"] == 21
    assert result["total_lines"] == 2
    assert result["truncated"] is False
    assert len(result["content_sha256"]) == 64
    assert (
        result["content_is_untrusted"]
        is True
    )
    assert "resolved_path" not in result


def test_reads_utf8_file_with_bom(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "notas.txt"
    file_path.write_bytes(
        b"\xef\xbb\xbf"
        + "Información".encode("utf-8")
    )

    configure_root(monkeypatch, tmp_path)

    result = (
        file_read_text._collect_file_text(
            build_arguments("notas.txt")
        )
    )

    assert result["encoding"] == "utf-8-sig"
    assert result["content"] == "Información"
    assert result["total_characters"] == 11


def test_truncates_long_text(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "notas.txt"
    file_path.write_bytes(
        b"uno\ndos\ntres"
    )

    configure_root(monkeypatch, tmp_path)

    monkeypatch.setattr(
        file_read_text,
        "MAX_RETURNED_CHARACTERS",
        8,
    )

    result = (
        file_read_text._collect_file_text(
            build_arguments("notas.txt")
        )
    )

    assert result["content"] == "uno\ndos\n"
    assert result["returned_characters"] == 8
    assert result["total_characters"] == 12
    assert result["total_lines"] == 3
    assert result["truncated"] is True


def test_rejects_directory(
    tmp_path,
    monkeypatch,
) -> None:
    directory = tmp_path / "Documentos"
    directory.mkdir()

    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        IsADirectoryError,
        match="corresponde a una carpeta",
    ):
        file_read_text._collect_file_text(
            build_arguments("Documentos")
        )


def test_rejects_protected_file_name(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = (
        tmp_path / "recovery-codes.txt"
    )
    file_path.write_text(
        "código privado",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        PermissionError,
        match="archivo solicitado está protegido",
    ):
        file_read_text._collect_file_text(
            build_arguments(
                "recovery-codes.txt"
            )
        )


def test_rejects_unsupported_extension(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "documento.pdf"
    file_path.write_bytes(b"%PDF-1.7")

    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        ValueError,
        match="formato del archivo",
    ):
        file_read_text._collect_file_text(
            build_arguments("documento.pdf")
        )


def test_rejects_oversized_text_file(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "grande.txt"
    file_path.write_text(
        "NARA!",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    monkeypatch.setattr(
        file_read_text,
        "MAX_TEXT_FILE_SIZE_BYTES",
        4,
    )

    with pytest.raises(
        ValueError,
        match="tamaño máximo",
    ):
        file_read_text._collect_file_text(
            build_arguments("grande.txt")
        )


def test_rejects_invalid_utf8(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "binario.txt"
    file_path.write_bytes(
        b"\xff\xfe\x00\x01"
    )

    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        ValueError,
        match="texto UTF-8 válido",
    ):
        file_read_text._collect_file_text(
            build_arguments("binario.txt")
        )


def test_rejects_reparse_point(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "enlace.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    monkeypatch.setattr(
        file_read_text,
        "_is_reparse_point",
        lambda metadata: True,
    )

    with pytest.raises(
        PermissionError,
        match="puntos de reanálisis",
    ):
        file_read_text._collect_file_text(
            build_arguments("enlace.txt")
        )


def test_verifies_consistent_file_read(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido verificado",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = build_arguments(
        "informe.txt"
    )
    output = (
        file_read_text._collect_file_text(
            arguments
        )
    )

    verification = asyncio.run(
        file_read_text.verify_file_read_text(
            arguments,
            output,
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_rejects_tampered_file_content(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido original",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = build_arguments(
        "informe.txt"
    )
    output = (
        file_read_text._collect_file_text(
            arguments
        )
    )
    output["content"] = "contenido alterado"

    verification = asyncio.run(
        file_read_text.verify_file_read_text(
            arguments,
            output,
        )
    )

    assert verification.passed is False
    assert verification.evidence["issues"]


def test_rejects_stale_file_read(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "informe.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    arguments = build_arguments(
        "informe.txt"
    )
    output = (
        file_read_text._collect_file_text(
            arguments
        )
    )
    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=2)
    ).isoformat()

    verification = asyncio.run(
        file_read_text.verify_file_read_text(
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