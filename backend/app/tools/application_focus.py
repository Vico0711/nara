import asyncio
import ctypes
import os
import time
from ctypes import wintypes
from datetime import datetime, timezone
from typing import Any

import psutil

from ..config import AuthorizedApplication
from .application_open import _get_authorized_application
from .runtime import VerificationResult


FOREGROUND_TIMEOUT_SECONDS = 2.0
FOREGROUND_POLL_SECONDS = 0.1
WINDOW_RESTORE = 9

EXCLUDED_WINDOW_CLASSES = {
    "progman",
    "workerw",
    "shell_traywnd",
    "shell_secondarytraywnd",
}


def _get_user32():
    if os.name != "nt":
        raise RuntimeError(
            "El enfoque de aplicaciones solo está disponible "
            "en Windows."
        )

    return ctypes.windll.user32


def _window_thread_and_process_id(
    window_handle: int,
) -> tuple[int, int]:
    user32 = _get_user32()
    process_id = ctypes.c_ulong()

    get_window_thread_process_id = (
        user32.GetWindowThreadProcessId
    )
    get_window_thread_process_id.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ulong),
    ]
    get_window_thread_process_id.restype = (
        ctypes.c_ulong
    )

    thread_id = get_window_thread_process_id(
        ctypes.c_void_p(window_handle),
        ctypes.byref(process_id),
    )

    return int(thread_id), int(process_id.value)


def _window_process_name(
    window_handle: int,
) -> tuple[str | None, bool]:
    _, process_id = _window_thread_and_process_id(
        window_handle
    )

    if process_id == 0:
        return None, False

    try:
        process_name = psutil.Process(
            process_id
        ).name()
    except psutil.AccessDenied:
        return None, True
    except (
        psutil.NoSuchProcess,
        psutil.ZombieProcess,
    ):
        return None, False

    return process_name, False


def _window_class_name(
    window_handle: int,
) -> str:
    user32 = _get_user32()
    buffer = ctypes.create_unicode_buffer(256)

    get_class_name = user32.GetClassNameW
    get_class_name.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_int,
    ]
    get_class_name.restype = ctypes.c_int

    length = get_class_name(
        ctypes.c_void_p(window_handle),
        buffer,
        len(buffer),
    )

    if length <= 0:
        return ""

    return buffer.value


def _find_application_windows(
    application: AuthorizedApplication,
) -> tuple[list[int], int]:
    user32 = _get_user32()

    allowed_process_names = {
        process_name.casefold()
        for process_name in application.process_names
    }

    window_handles: list[int] = []
    access_denied_count = 0

    callback_type = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )

    def inspect_window(
        raw_window_handle,
        raw_parameter,
    ) -> bool:
        del raw_parameter

        nonlocal access_denied_count

        window_handle = int(
            raw_window_handle or 0
        )

        if window_handle == 0:
            return True

        if not user32.IsWindowVisible(
            ctypes.c_void_p(window_handle)
        ):
            return True

        if (
            user32.GetWindowTextLengthW(
                ctypes.c_void_p(window_handle)
            )
            <= 0
        ):
            return True

        window_class_name = _window_class_name(
            window_handle
        ).casefold()

        if (
            window_class_name
            in EXCLUDED_WINDOW_CLASSES
        ):
            return True

        process_name, access_denied = (
            _window_process_name(window_handle)
        )

        if access_denied:
            access_denied_count += 1
            return True

        if (
            process_name is not None
            and process_name.casefold()
            in allowed_process_names
        ):
            window_handles.append(window_handle)

        return True

    callback = callback_type(inspect_window)

    enumeration_succeeded = user32.EnumWindows(
        callback,
        None,
    )

    if not enumeration_succeeded:
        raise RuntimeError(
            "Windows no permitió enumerar las ventanas "
            "abiertas."
        )

    return window_handles, access_denied_count


def _get_foreground_window() -> int:
    user32 = _get_user32()
    get_foreground_window = (
        user32.GetForegroundWindow
    )
    get_foreground_window.argtypes = []
    get_foreground_window.restype = ctypes.c_void_p

    return int(get_foreground_window() or 0)


def _application_is_foreground(
    application: AuthorizedApplication,
) -> bool:
    foreground_window = _get_foreground_window()

    if foreground_window == 0:
        return False

    process_name, _ = _window_process_name(
        foreground_window
    )

    if process_name is None:
        return False

    allowed_process_names = {
        candidate.casefold()
        for candidate in application.process_names
    }

    return (
        process_name.casefold()
        in allowed_process_names
    )


def _is_window_minimized(
    window_handle: int,
) -> bool:
    user32 = _get_user32()
    is_iconic = user32.IsIconic
    is_iconic.argtypes = [ctypes.c_void_p]
    is_iconic.restype = wintypes.BOOL

    return bool(
        is_iconic(
            ctypes.c_void_p(window_handle)
        )
    )


def _restore_window(
    window_handle: int,
) -> None:
    user32 = _get_user32()
    show_window_async = user32.ShowWindowAsync
    show_window_async.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    show_window_async.restype = wintypes.BOOL

    show_window_async(
        ctypes.c_void_p(window_handle),
        WINDOW_RESTORE,
    )


def _ensure_current_thread_message_queue() -> None:
    user32 = _get_user32()
    message = wintypes.MSG()

    peek_message = user32.PeekMessageW
    peek_message.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
    ]
    peek_message.restype = wintypes.BOOL

    # PM_NOREMOVE. La llamada crea la cola del hilo si
    # todavía no existe, sin consumir mensajes.
    peek_message(
        ctypes.byref(message),
        None,
        0,
        0,
        0,
    )


def _current_thread_id() -> int:
    kernel32 = ctypes.windll.kernel32
    get_current_thread_id = (
        kernel32.GetCurrentThreadId
    )
    get_current_thread_id.argtypes = []
    get_current_thread_id.restype = ctypes.c_ulong

    return int(get_current_thread_id())


def _request_window_focus(
    window_handle: int,
) -> bool:
    user32 = _get_user32()

    target_thread_id, _ = (
        _window_thread_and_process_id(
            window_handle
        )
    )
    foreground_window = _get_foreground_window()

    if foreground_window:
        foreground_thread_id, _ = (
            _window_thread_and_process_id(
                foreground_window
            )
        )
    else:
        foreground_thread_id = 0

    _ensure_current_thread_message_queue()
    current_thread_id = _current_thread_id()

    attach_thread_input = user32.AttachThreadInput
    attach_thread_input.argtypes = [
        ctypes.c_ulong,
        ctypes.c_ulong,
        wintypes.BOOL,
    ]
    attach_thread_input.restype = wintypes.BOOL

    attached_pairs: list[tuple[int, int]] = []

    candidate_pairs = (
        (
            current_thread_id,
            foreground_thread_id,
        ),
        (
            current_thread_id,
            target_thread_id,
        ),
    )

    for source_thread_id, target_id in candidate_pairs:
        if (
            source_thread_id == 0
            or target_id == 0
            or source_thread_id == target_id
        ):
            continue

        attached = bool(
            attach_thread_input(
                source_thread_id,
                target_id,
                True,
            )
        )

        if attached:
            attached_pairs.append(
                (
                    source_thread_id,
                    target_id,
                )
            )

    native_handle = ctypes.c_void_p(
        window_handle
    )

    bring_window_to_top = user32.BringWindowToTop
    bring_window_to_top.argtypes = [
        ctypes.c_void_p
    ]
    bring_window_to_top.restype = wintypes.BOOL

    set_foreground_window = (
        user32.SetForegroundWindow
    )
    set_foreground_window.argtypes = [
        ctypes.c_void_p
    ]
    set_foreground_window.restype = wintypes.BOOL

    set_active_window = user32.SetActiveWindow
    set_active_window.argtypes = [ctypes.c_void_p]
    set_active_window.restype = ctypes.c_void_p

    set_focus = user32.SetFocus
    set_focus.argtypes = [ctypes.c_void_p]
    set_focus.restype = ctypes.c_void_p

    try:
        bring_window_to_top(native_handle)
        foreground_accepted = bool(
            set_foreground_window(native_handle)
        )
        set_active_window(native_handle)
        set_focus(native_handle)

        return (
            foreground_accepted
            or _get_foreground_window()
            == window_handle
        )
    finally:
        for source_thread_id, target_id in reversed(
            attached_pairs
        ):
            attach_thread_input(
                source_thread_id,
                target_id,
                False,
            )


def _wait_until_application_foreground(
    application: AuthorizedApplication,
) -> bool:
    deadline = (
        time.monotonic()
        + FOREGROUND_TIMEOUT_SECONDS
    )

    while time.monotonic() < deadline:
        if _application_is_foreground(application):
            return True

        time.sleep(FOREGROUND_POLL_SECONDS)

    return _application_is_foreground(application)


def _execute_application_focus(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    if set(arguments) != {"application_id"}:
        raise ValueError(
            "La herramienta requiere únicamente "
            "application_id."
        )

    application_id = arguments.get(
        "application_id"
    )

    if not isinstance(application_id, str):
        raise ValueError(
            "application_id debe ser una cadena."
        )

    application = _get_authorized_application(
        application_id
    )

    window_handles, access_denied_count = (
        _find_application_windows(application)
    )

    if not window_handles:
        raise RuntimeError(
            f"No se encontró una ventana visible de "
            f"{application.display_name}. La herramienta "
            "de enfoque no abre aplicaciones."
        )

    selected_window = window_handles[0]

    was_foreground = _application_is_foreground(
        application
    )
    was_minimized = _is_window_minimized(
        selected_window
    )

    restore_requested = was_minimized

    if restore_requested:
        _restore_window(selected_window)

    focus_request_sent = not was_foreground

    if focus_request_sent:
        focus_api_accepted = (
            _request_window_focus(
                selected_window
            )
        )
        foreground_after = (
            _wait_until_application_foreground(
                application
            )
        )
    else:
        focus_api_accepted = True
        foreground_after = True

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "application_id": (
            application.application_id
        ),
        "display_name": application.display_name,
        "visible_window_count": len(
            window_handles
        ),
        "was_foreground": was_foreground,
        "was_minimized": was_minimized,
        "restore_requested": restore_requested,
        "focus_request_sent": focus_request_sent,
        "focus_api_accepted": focus_api_accepted,
        "foreground_after": foreground_after,
        "access_denied_count": (
            access_denied_count
        ),
    }


async def execute_application_focus(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _execute_application_focus,
        arguments,
    )


def _verify_application_focus(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    application_id = arguments.get(
        "application_id"
    )

    try:
        application = _get_authorized_application(
            application_id
        )
    except (TypeError, ValueError):
        return VerificationResult(
            passed=False,
            summary=(
                "El enfoque de la aplicación no superó "
                "la verificación."
            ),
            evidence={
                "issues": [
                    "La aplicación solicitada no está "
                    "autorizada."
                ],
            },
        )

    try:
        captured_at = datetime.fromisoformat(
            output["captured_at"].replace(
                "Z",
                "+00:00",
            )
        )

        if captured_at.tzinfo is None:
            issues.append(
                "La marca temporal no incluye zona horaria."
            )
        else:
            age_seconds = abs(
                (
                    datetime.now(timezone.utc)
                    - captured_at.astimezone(
                        timezone.utc
                    )
                ).total_seconds()
            )

            if age_seconds > 30:
                issues.append(
                    "La comprobación no corresponde a una "
                    "ejecución reciente."
                )
    except (KeyError, TypeError, ValueError):
        issues.append(
            "La marca temporal no es válida."
        )

    if (
        output.get("application_id")
        != application.application_id
    ):
        issues.append(
            "La aplicación enfocada no coincide con la "
            "solicitada."
        )

    if (
        output.get("display_name")
        != application.display_name
    ):
        issues.append(
            "El nombre de la aplicación no coincide con "
            "el catálogo autorizado."
        )

    visible_window_count = output.get(
        "visible_window_count"
    )

    if (
        not isinstance(visible_window_count, int)
        or isinstance(visible_window_count, bool)
        or visible_window_count < 1
    ):
        issues.append(
            "No se informó una ventana visible válida."
        )

    was_foreground = output.get(
        "was_foreground"
    )
    was_minimized = output.get(
        "was_minimized"
    )
    restore_requested = output.get(
        "restore_requested"
    )
    focus_request_sent = output.get(
        "focus_request_sent"
    )
    foreground_after = output.get(
        "foreground_after"
    )

    boolean_values = (
        was_foreground,
        was_minimized,
        restore_requested,
        focus_request_sent,
        output.get("focus_api_accepted"),
        foreground_after,
    )

    if not all(
        isinstance(value, bool)
        for value in boolean_values
    ):
        issues.append(
            "El resultado contiene indicadores de enfoque "
            "inválidos."
        )
    else:
        if restore_requested != was_minimized:
            issues.append(
                "La restauración solicitada no coincide "
                "con el estado minimizado observado."
            )

        if (
            was_foreground
            and focus_request_sent
        ):
            issues.append(
                "Se informó una solicitud de enfoque "
                "innecesaria."
            )

        if (
            not was_foreground
            and not focus_request_sent
        ):
            issues.append(
                "No se solicitó el enfoque de una "
                "aplicación que no estaba en primer plano."
            )

        if not foreground_after:
            issues.append(
                "La aplicación no quedó en primer plano."
            )

    access_denied_count = output.get(
        "access_denied_count"
    )

    if (
        not isinstance(access_denied_count, int)
        or isinstance(access_denied_count, bool)
        or access_denied_count < 0
    ):
        issues.append(
            "El contador de accesos denegados no es válido."
        )

    try:
        observed_foreground = (
            _application_is_foreground(
                application
            )
        )
    except Exception:
        observed_foreground = False
        issues.append(
            "No fue posible comprobar nuevamente la "
            "ventana en primer plano."
        )
    else:
        if not observed_foreground:
            issues.append(
                "La comprobación actual no identifica la "
                "aplicación en primer plano."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "El enfoque de la aplicación autorizada fue "
            "verificado."
            if passed
            else
            "El enfoque de la aplicación no superó la "
            "verificación."
        ),
        evidence={
            "application_id": (
                application.application_id
            ),
            "observed_foreground": (
                observed_foreground
            ),
            "issues": issues,
        },
    )


async def verify_application_focus(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    return await asyncio.to_thread(
        _verify_application_focus,
        arguments,
        output,
    )
