import asyncio
import ctypes
import os
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from ..config import (
    AUTHORIZED_APPLICATIONS,
    AuthorizedApplication,
)
from .application_status import _scan_process_names
from .runtime import VerificationResult


LAUNCH_VERIFICATION_TIMEOUT_SECONDS = 5.0
LAUNCH_POLL_INTERVAL_SECONDS = 0.2
WINDOW_SHOW_NORMAL = 1


def _authorized_applications_by_id(
) -> dict[str, AuthorizedApplication]:
    return {
        application.application_id: application
        for application in AUTHORIZED_APPLICATIONS
    }


def _get_authorized_application(
    application_id: str,
) -> AuthorizedApplication:
    application = _authorized_applications_by_id().get(
        application_id
    )

    if application is None:
        raise ValueError(
            "La aplicación solicitada no está autorizada."
        )

    return application


def _application_process_count(
    application: AuthorizedApplication,
    process_counts: Counter[str],
) -> int:
    return sum(
        process_counts[process_name.casefold()]
        for process_name in application.process_names
    )


def _launch_target(
    launch_target: str,
) -> None:
    if os.name != "nt":
        raise RuntimeError(
            "La apertura de aplicaciones solo está "
            "disponible en Windows."
        )

    shell_execute = (
        ctypes.windll.shell32.ShellExecuteW
    )
    shell_execute.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_int,
    ]
    shell_execute.restype = ctypes.c_void_p

    result = shell_execute(
        None,
        "open",
        launch_target,
        None,
        None,
        WINDOW_SHOW_NORMAL,
    )
    result_code = int(result or 0)

    if result_code <= 32:
        raise RuntimeError(
            "Windows rechazó la solicitud de apertura "
            f"con el código {result_code}."
        )


def _wait_until_running(
    application: AuthorizedApplication,
) -> tuple[int, int]:
    deadline = (
        time.monotonic()
        + LAUNCH_VERIFICATION_TIMEOUT_SECONDS
    )
    process_count = 0
    access_denied_count = 0

    while True:
        process_counts, access_denied_count = (
            _scan_process_names()
        )
        process_count = _application_process_count(
            application,
            process_counts,
        )

        if process_count > 0:
            return process_count, access_denied_count

        if time.monotonic() >= deadline:
            return process_count, access_denied_count

        time.sleep(
            LAUNCH_POLL_INTERVAL_SECONDS
        )


def _open_application(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    if set(arguments) != {"application_id"}:
        raise ValueError(
            "La solicitud de apertura no tiene el "
            "formato permitido."
        )

    application_id = arguments.get("application_id")

    if not isinstance(application_id, str):
        raise ValueError(
            "El identificador de la aplicación no es válido."
        )

    application = _get_authorized_application(
        application_id
    )

    process_counts_before, _ = _scan_process_names()
    process_count_before = _application_process_count(
        application,
        process_counts_before,
    )

    _launch_target(application.launch_target)

    (
        process_count_after,
        access_denied_count,
    ) = _wait_until_running(application)

    return {
        "captured_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "application_id": application.application_id,
        "display_name": application.display_name,
        "launch_accepted": True,
        "was_running": process_count_before > 0,
        "running_after": process_count_after > 0,
        "process_count_before": process_count_before,
        "process_count_after": process_count_after,
        "access_denied_count": access_denied_count,
    }


async def execute_application_open(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _open_application,
        arguments,
    )


def _non_negative_integer(
    value: Any,
) -> int | None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
    ):
        return None

    return value


def _verify_application_open(
    output: dict[str, Any],
) -> VerificationResult:
    issues: list[str] = []

    try:
        captured_at = datetime.fromisoformat(
            output["captured_at"].replace(
                "Z",
                "+00:00",
            )
        )

        if (
            captured_at.tzinfo is None
            or captured_at.utcoffset() is None
        ):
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
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
    ):
        issues.append(
            "La marca temporal no es válida."
        )

    application_id = output.get("application_id")
    application = (
        _authorized_applications_by_id().get(
            application_id
        )
        if isinstance(application_id, str)
        else None
    )

    if application is None:
        issues.append(
            "El resultado corresponde a una aplicación "
            "no autorizada."
        )
    elif (
        output.get("display_name")
        != application.display_name
    ):
        issues.append(
            "El nombre visible no coincide con el "
            "catálogo autorizado."
        )

    process_count_before = _non_negative_integer(
        output.get("process_count_before")
    )
    process_count_after = _non_negative_integer(
        output.get("process_count_after")
    )
    access_denied_count = _non_negative_integer(
        output.get("access_denied_count")
    )

    if process_count_before is None:
        issues.append(
            "La cantidad inicial de procesos no es válida."
        )
    elif (
        output.get("was_running")
        != (process_count_before > 0)
    ):
        issues.append(
            "El estado inicial no coincide con la "
            "cantidad de procesos."
        )

    if process_count_after is None:
        issues.append(
            "La cantidad final de procesos no es válida."
        )
    elif (
        output.get("running_after")
        != (process_count_after > 0)
    ):
        issues.append(
            "El estado final no coincide con la "
            "cantidad de procesos."
        )

    if access_denied_count is None:
        issues.append(
            "La cantidad de restricciones de acceso "
            "no es válida."
        )

    if output.get("launch_accepted") is not True:
        issues.append(
            "Windows no confirmó la recepción de la "
            "solicitud de apertura."
        )

    if output.get("running_after") is not True:
        issues.append(
            "La aplicación no fue detectada después de "
            "la solicitud de apertura."
        )

    observed_process_count = 0
    observed_access_denied_count = 0

    if application is not None:
        (
            observed_counts,
            observed_access_denied_count,
        ) = _scan_process_names()
        observed_process_count = (
            _application_process_count(
                application,
                observed_counts,
            )
        )

        if observed_process_count == 0:
            issues.append(
                "La aplicación no permaneció en ejecución "
                "durante la verificación."
            )

    passed = not issues

    return VerificationResult(
        passed=passed,
        summary=(
            "La apertura de la aplicación autorizada "
            "fue verificada."
            if passed
            else (
                "La apertura de la aplicación no superó "
                "la verificación."
            )
        ),
        evidence={
            "application_id": application_id,
            "observed_process_count": (
                observed_process_count
            ),
            "observed_access_denied_count": (
                observed_access_denied_count
            ),
            "issues": issues,
        },
    )


async def verify_application_open(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    application_id = arguments.get("application_id")

    if (
        not isinstance(application_id, str)
        or application_id
        != output.get("application_id")
    ):
        return VerificationResult(
            passed=False,
            summary=(
                "La aplicación abierta no coincide con "
                "la solicitud confirmada."
            ),
            evidence={
                "requested_application_id": application_id,
                "reported_application_id": output.get(
                    "application_id"
                ),
                "issues": [
                    (
                        "El resultado no corresponde a la "
                        "solicitud confirmada."
                    )
                ],
            },
        )

    return await asyncio.to_thread(
        _verify_application_open,
        output,
    )