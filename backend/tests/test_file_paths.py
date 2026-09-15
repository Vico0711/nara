import pytest

from app.config import AuthorizedFileRoot
from app.tools import file_paths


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


def test_normalizes_relative_paths() -> None:
    assert (
        file_paths.normalize_relative_path("")
        == "."
    )
    assert (
        file_paths.normalize_relative_path(".")
        == "."
    )
    assert (
        file_paths.normalize_relative_path(
            r"nara\backend"
        )
        == "nara/backend"
    )


def test_resolves_nested_authorized_path(
    tmp_path,
    monkeypatch,
) -> None:
    root_path = tmp_path / "Desktop"
    nested_path = root_path / "nara"
    nested_path.mkdir(parents=True)

    file_path = nested_path / "README.md"
    file_path.write_text(
        "NARA",
        encoding="utf-8",
    )

    configure_root(monkeypatch, root_path)

    resolution = (
        file_paths.resolve_authorized_path(
            {
                "root_id": "desktop",
                "relative_path": (
                    r"nara\README.md"
                ),
            }
        )
    )

    assert resolution.root.root_id == "desktop"
    assert (
        resolution.relative_path
        == "nara/README.md"
    )
    assert (
        resolution.root_path
        == root_path.resolve()
    )
    assert resolution.requested_path == file_path
    assert (
        resolution.resolved_path
        == file_path.resolve()
    )


def test_rejects_unsafe_relative_paths(
    tmp_path,
    monkeypatch,
) -> None:
    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        PermissionError,
        match="salir de la raíz",
    ):
        file_paths.resolve_authorized_path(
            {
                "root_id": "desktop",
                "relative_path": "../Documents",
            }
        )

    with pytest.raises(
        PermissionError,
        match="rutas relativas",
    ):
        file_paths.resolve_authorized_path(
            {
                "root_id": "desktop",
                "relative_path": (
                    r"C:\Windows"
                ),
            }
        )


def test_rejects_resolved_escape(
    tmp_path,
    monkeypatch,
) -> None:
    root_path = tmp_path / "Desktop"
    root_path.mkdir()

    escaped_path = root_path / "outside-link"
    escaped_path.mkdir()

    outside_path = tmp_path / "outside"
    outside_path.mkdir()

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
        file_paths.resolve_authorized_path(
            {
                "root_id": "desktop",
                "relative_path": "outside-link",
            }
        )


def test_directory_resolution_rejects_file(
    tmp_path,
    monkeypatch,
) -> None:
    file_path = tmp_path / "document.txt"
    file_path.write_text(
        "contenido",
        encoding="utf-8",
    )

    configure_root(monkeypatch, tmp_path)

    with pytest.raises(
        NotADirectoryError,
        match="no corresponde a una carpeta",
    ):
        file_paths.resolve_authorized_directory(
            {
                "root_id": "desktop",
                "relative_path": "document.txt",
            }
        )