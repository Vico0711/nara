import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from .runtime import VerificationResult
from .system_gpu import (
    execute_system_gpu,
    verify_system_gpu,
)
from .system_processes import (
    execute_system_processes,
    verify_system_processes,
)
from .system_recent_errors import (
    execute_system_recent_errors,
    verify_system_recent_errors,
)
from .system_resources import (
    execute_system_resources,
    verify_system_resources,
)
from .system_status import (
    execute_system_status,
    verify_system_status,
)


CHECK_TIMEOUT_SECONDS = 15

CheckExecutor = Callable[
    [dict[str, Any]],
    Awaitable[dict[str, Any]],
]

CheckVerifier = Callable[
    [dict[str, Any], dict[str, Any]],
    Awaitable[VerificationResult],
]

CheckDefinition = tuple[
    str,
    CheckExecutor,
    CheckVerifier,
]

CHECK_DEFINITIONS: tuple[CheckDefinition, ...] = (
    (
        "status",
        execute_system_status,
        verify_system_status,
    ),
    (
        "resources",
        execute_system_resources,
        verify_system_resources,
    ),
    (
        "gpu",
        execute_system_gpu,
        verify_system_gpu,
    ),
    (
        "processes",
        execute_system_processes,
        verify_system_processes,
    ),
    (
        "recent_errors",
        execute_system_recent_errors,
        verify_system_recent_errors,
    ),
)


async def _run_check(
    name: str,
    executor: CheckExecutor,
    verifier: CheckVerifier,
) -> dict[str, Any]:
    try:
        output = await asyncio.wait_for(
            executor({}),
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        return {
            "name": name,
            "status": "execution_failed",
            "summary": (
                "La comprobación superó su tiempo máximo."
            ),
            "data": None,
        }
    except Exception:
        return {
            "name": name,
            "status": "execution_failed",
            "summary": (
                "La comprobación no pudo completarse."
            ),
            "data": None,
        }

    try:
        verification = await asyncio.wait_for(
            verifier({}, output),
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        return {
            "name": name,
            "status": "verification_failed",
            "summary": (
                "La verificación superó su tiempo máximo."
            ),
            "data": None,
        }
    except Exception:
        return {
            "name": name,
            "status": "verification_failed",
            "summary": (
                "No fue posible verificar la comprobación."
            ),
            "data": None,
        }

    if not verification.passed:
        return {
            "name": name,
            "status": "verification_failed",
            "summary": verification.summary,
            "data": None,
        }

    return {
        "name": name,
        "status": "success",
        "summary": verification.summary,
        "data": output,
    }


async def execute_system_diagnostics(
    arguments: dict[str, Any],
) -> dict[str, Any]:
    del arguments

    checks = list(
        await asyncio.gather(
            *(
                _run_check(
                    name,
                    executor,
                    verifier,
                )
                for (
                    name,
                    executor,
                    verifier,
                ) in CHECK_DEFINITIONS
            )
        )
    )

    successful_check_count = sum(
        check["status"] == "success"
        for check in checks
    )

    return {
        "captured_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "complete": (
            successful_check_count
            == len(CHECK_DEFINITIONS)
        ),
        "check_count": len(CHECK_DEFINITIONS),
        "successful_check_count": (
            successful_check_count
        ),
        "checks": checks,
    }


async def verify_system_diagnostics(
    arguments: dict[str, Any],
    output: dict[str, Any],
) -> VerificationResult:
    del arguments

    issues: list[str] = []

    try:
        captured_at = datetime.fromisoformat(
            str(output["captured_at"]).replace(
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
                    - captured_at.astimezone(timezone.utc)
                ).total_seconds()
            )

            if age_seconds > 30:
                issues.append(
                    "El autoanálisis no corresponde "
                    "a una captura reciente."
                )
    except (KeyError, TypeError, ValueError):
        issues.append(
            "La marca temporal del autoanálisis "
            "no es válida."
        )

    checks = output.get("checks")

    if not isinstance(checks, list):
        issues.append(
            "La colección de comprobaciones no es válida."
        )
        checks = []

    expected_names = [
        name
        for name, _, _ in CHECK_DEFINITIONS
    ]
    reported_names = [
        (
            check.get("name")
            if isinstance(check, dict)
            else None
        )
        for check in checks
    ]

    if reported_names != expected_names:
        issues.append(
            "Las comprobaciones informadas no coinciden "
            "con el diagnóstico esperado."
        )

    definitions_by_name = {
        name: verifier
        for name, _, verifier in CHECK_DEFINITIONS
    }

    successful_check_count = 0
    incomplete_checks: list[str] = []

    for check in checks:
        if not isinstance(check, dict):
            continue

        name = check.get("name")
        status = check.get("status")
        data = check.get("data")

        if status not in {
            "success",
            "execution_failed",
            "verification_failed",
        }:
            issues.append(
                f"La comprobación {name!r} tiene "
                "un estado no válido."
            )
            continue

        if status != "success":
            incomplete_checks.append(str(name))

            if data is not None:
                issues.append(
                    f"La comprobación {name!r} expuso "
                    "datos sin verificar."
                )

            continue

        successful_check_count += 1

        if not isinstance(data, dict):
            issues.append(
                f"La comprobación {name!r} no contiene "
                "datos válidos."
            )
            continue

        verifier = definitions_by_name.get(str(name))

        if verifier is None:
            issues.append(
                f"La comprobación {name!r} no tiene "
                "un verificador conocido."
            )
            continue

        try:
            verification = await asyncio.wait_for(
                verifier({}, data),
                timeout=CHECK_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            issues.append(
                f"La reverificación de {name!r} "
                "superó su tiempo máximo."
            )
            continue
        except Exception:
            issues.append(
                f"No fue posible reverificar {name!r}."
            )
            continue

        if not verification.passed:
            issues.append(
                f"La comprobación {name!r} no superó "
                "la reverificación."
            )

    expected_check_count = len(CHECK_DEFINITIONS)

    if output.get("check_count") != expected_check_count:
        issues.append(
            "La cantidad total de comprobaciones "
            "no coincide."
        )

    if (
        output.get("successful_check_count")
        != successful_check_count
    ):
        issues.append(
            "La cantidad de comprobaciones exitosas "
            "no coincide."
        )

    expected_complete = (
        successful_check_count == expected_check_count
    )

    if output.get("complete") != expected_complete:
        issues.append(
            "El indicador de diagnóstico completo "
            "no coincide."
        )

    passed = not issues

    if passed and expected_complete:
        summary = (
            "El autoanálisis completo fue verificado."
        )
    elif passed:
        summary = (
            "El autoanálisis parcial fue verificado."
        )
    else:
        summary = (
            "El autoanálisis no superó la verificación."
        )

    return VerificationResult(
        passed=passed,
        summary=summary,
        evidence={
            "expected_check_count": expected_check_count,
            "successful_check_count": (
                successful_check_count
            ),
            "incomplete_checks": incomplete_checks,
            "issues": issues,
        },
    )