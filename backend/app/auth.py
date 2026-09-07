import os
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import Header, HTTPException, status

from . import database


SESSION_TOKEN_FILENAME = "session.token"
MIN_TOKEN_LENGTH = 32
MAX_TOKEN_LENGTH = 256


class SessionTokenManager:
    def __init__(self) -> None:
        self._token: str | None = None

    @property
    def token_path(self) -> Path:
        return (
            database.DATA_DIRECTORY
            / SESSION_TOKEN_FILENAME
        )

    def start_session(self) -> None:
        token = secrets.token_urlsafe(32)
        token_path = self.token_path
        temporary_path = token_path.with_suffix(".tmp")

        token_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            temporary_path.write_text(
                token,
                encoding="utf-8",
            )

            if os.name != "nt":
                temporary_path.chmod(0o600)

            os.replace(temporary_path, token_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

        self._token = token

    def stop_session(self) -> None:
        current_token = self._token
        self._token = None

        if current_token is None:
            return

        try:
            stored_token = self.token_path.read_text(
                encoding="utf-8"
            ).strip()
        except OSError:
            return

        if secrets.compare_digest(
            stored_token,
            current_token,
        ):
            try:
                self.token_path.unlink(missing_ok=True)
            except OSError:
                pass

    def is_valid(self, candidate: str) -> bool:
        if self._token is None:
            return False

        if not MIN_TOKEN_LENGTH <= len(candidate) <= MAX_TOKEN_LENGTH:
            return False

        return secrets.compare_digest(
            candidate,
            self._token,
        )


session_token_manager = SessionTokenManager()


async def require_session_token(
    x_nara_session: Annotated[
        str | None,
        Header(alias="X-NARA-Session"),
    ] = None,
) -> None:
    if (
        x_nara_session is None
        or not session_token_manager.is_valid(
            x_nara_session
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La credencial de sesión no es válida.",
        )