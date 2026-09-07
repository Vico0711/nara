from app import database
from app.auth import SessionTokenManager


def create_manager(
    tmp_path,
    monkeypatch,
) -> SessionTokenManager:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-test.db",
    )

    return SessionTokenManager()


def test_start_session_creates_token_file(
    tmp_path,
    monkeypatch,
) -> None:
    manager = create_manager(tmp_path, monkeypatch)

    manager.start_session()

    stored_token = manager.token_path.read_text(
        encoding="utf-8"
    )

    assert manager.token_path.exists()
    assert len(stored_token) >= 32
    assert manager.is_valid(stored_token)


def test_start_session_rotates_token(
    tmp_path,
    monkeypatch,
) -> None:
    manager = create_manager(tmp_path, monkeypatch)

    manager.start_session()
    first_token = manager.token_path.read_text(
        encoding="utf-8"
    )

    manager.start_session()
    second_token = manager.token_path.read_text(
        encoding="utf-8"
    )

    assert first_token != second_token
    assert not manager.is_valid(first_token)
    assert manager.is_valid(second_token)


def test_stop_session_removes_token(
    tmp_path,
    monkeypatch,
) -> None:
    manager = create_manager(tmp_path, monkeypatch)

    manager.start_session()
    assert manager.token_path.exists()

    manager.stop_session()

    assert not manager.token_path.exists()


def test_rejects_invalid_tokens(
    tmp_path,
    monkeypatch,
) -> None:
    manager = create_manager(tmp_path, monkeypatch)

    assert not manager.is_valid("missing-session")

    manager.start_session()

    assert not manager.is_valid("")
    assert not manager.is_valid("short")
    assert not manager.is_valid("x" * 300)