import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.tools import application_focus
from app.tools.builtin import (
    APPLICATION_FOCUS_TOOL_NAME,
    register_builtin_tools,
)
from app.tools.runtime import (
    tool_executor_registry,
    tool_verifier_registry,
)


TOOL_NAME = "applications.focus"


def build_valid_output() -> dict:
    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "application_id": "notepad",
        "display_name": "Bloc de notas",
        "visible_window_count": 1,
        "was_foreground": False,
        "was_minimized": True,
        "restore_requested": True,
        "focus_request_sent": True,
        "focus_api_accepted": True,
        "foreground_after": True,
        "access_denied_count": 0,
    }


def test_application_focus_is_registered() -> None:
    register_builtin_tools()

    assert APPLICATION_FOCUS_TOOL_NAME == TOOL_NAME
    assert (
        tool_executor_registry.get(TOOL_NAME)
        is application_focus.execute_application_focus
    )
    assert (
        tool_verifier_registry.get(TOOL_NAME)
        is application_focus.verify_application_focus
    )


def test_focuses_and_restores_authorized_application(
    monkeypatch,
) -> None:
    restored: list[int] = []
    focused: list[int] = []

    monkeypatch.setattr(
        application_focus,
        "_find_application_windows",
        lambda application: ([101, 202], 0),
    )
    monkeypatch.setattr(
        application_focus,
        "_application_is_foreground",
        lambda application: False,
    )
    monkeypatch.setattr(
        application_focus,
        "_is_window_minimized",
        lambda window_handle: True,
    )
    monkeypatch.setattr(
        application_focus,
        "_restore_window",
        restored.append,
    )

    def request_focus(
        window_handle: int,
    ) -> bool:
        focused.append(window_handle)
        return True

    monkeypatch.setattr(
        application_focus,
        "_request_window_focus",
        request_focus,
    )
    monkeypatch.setattr(
        application_focus,
        "_wait_until_application_foreground",
        lambda application: True,
    )

    result = application_focus._execute_application_focus(
        {
            "application_id": "notepad",
        }
    )

    assert restored == [101]
    assert focused == [101]
    assert result["visible_window_count"] == 2
    assert result["was_minimized"] is True
    assert result["restore_requested"] is True
    assert result["focus_request_sent"] is True
    assert result["foreground_after"] is True

    assert "window_title" not in result
    assert "window_handle" not in result
    assert "process_id" not in result


def test_does_not_request_focus_when_already_foreground(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_focus,
        "_find_application_windows",
        lambda application: ([501], 0),
    )
    monkeypatch.setattr(
        application_focus,
        "_application_is_foreground",
        lambda application: True,
    )
    monkeypatch.setattr(
        application_focus,
        "_is_window_minimized",
        lambda window_handle: False,
    )

    def unexpected_focus(
        window_handle: int,
    ) -> bool:
        raise AssertionError(
            "No debía solicitar nuevamente el enfoque."
        )

    monkeypatch.setattr(
        application_focus,
        "_request_window_focus",
        unexpected_focus,
    )

    result = application_focus._execute_application_focus(
        {
            "application_id": "notepad",
        }
    )

    assert result["was_foreground"] is True
    assert result["focus_request_sent"] is False
    assert result["foreground_after"] is True


def test_rejects_unknown_application() -> None:
    with pytest.raises(ValueError):
        application_focus._execute_application_focus(
            {
                "application_id": "unknown",
            }
        )


def test_rejects_application_without_visible_window(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_focus,
        "_find_application_windows",
        lambda application: ([], 0),
    )

    with pytest.raises(
        RuntimeError,
        match="No se encontró una ventana visible",
    ):
        application_focus._execute_application_focus(
            {
                "application_id": "notepad",
            }
        )


def test_verifier_accepts_foreground_application(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        application_focus,
        "_application_is_foreground",
        lambda application: True,
    )

    verification = asyncio.run(
        application_focus.verify_application_focus(
            {
                "application_id": "notepad",
            },
            build_valid_output(),
        )
    )

    assert verification.passed is True
    assert verification.evidence["issues"] == []


def test_verifier_rejects_stale_or_unfocused_result(
    monkeypatch,
) -> None:
    output = build_valid_output()
    output["captured_at"] = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat()
    output["foreground_after"] = False

    monkeypatch.setattr(
        application_focus,
        "_application_is_foreground",
        lambda application: False,
    )

    verification = asyncio.run(
        application_focus.verify_application_focus(
            {
                "application_id": "notepad",
            },
            output,
        )
    )

    assert verification.passed is False
    assert (
        "La comprobación no corresponde a una "
        "ejecución reciente."
        in verification.evidence["issues"]
    )
    assert (
        "La aplicación no quedó en primer plano."
        in verification.evidence["issues"]
    )