from collections.abc import Callable, Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict

from .database import (
    get_permission_policy,
    record_audit_event,
)
from .tools.contracts import (
    ConfirmationMode,
    ToolContract,
)


class PermissionPolicy(str, Enum):
    DENY = "deny"
    ASK = "ask"
    ALLOW_SESSION = "allow_session"
    ALLOW_ALWAYS = "allow_always"


class PermissionDecisionStatus(str, Enum):
    ALLOWED = "allowed"
    CONFIRMATION_REQUIRED = "confirmation_required"
    DENIED = "denied"


class PermissionDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: PermissionDecisionStatus
    reason: str
    policy: PermissionPolicy | None = None


PolicyReader = Callable[[str, str], str | None]

AuditWriter = Callable[
    [str, str, str, Mapping[str, Any] | None],
    None,
]


class PermissionEngine:
    def __init__(
        self,
        policy_reader: PolicyReader = get_permission_policy,
        audit_writer: AuditWriter = record_audit_event,
    ) -> None:
        self._policy_reader = policy_reader
        self._audit_writer = audit_writer
        self._session_permissions: set[
            tuple[str, str]
        ] = set()

    def allow_for_session(
        self,
        contract: ToolContract,
    ) -> None:
        self._session_permissions.add(
            (
                contract.capability,
                contract.action,
            )
        )

    def clear_session_permissions(self) -> None:
        self._session_permissions.clear()

    def evaluate(
        self,
        contract: ToolContract,
        *,
        confirmed: bool = False,
    ) -> PermissionDecision:
        key = (
            contract.capability,
            contract.action,
        )

        try:
            stored_value = self._policy_reader(*key)
            stored_policy = (
                PermissionPolicy(stored_value)
                if stored_value is not None
                else None
            )
        except Exception:
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.DENIED,
                    reason=(
                        "No fue posible consultar las reglas "
                        "de permisos. La herramienta fue "
                        "bloqueada por seguridad."
                    ),
                ),
                confirmed=confirmed,
            )

        # Una denegación explícita siempre tiene prioridad,
        # incluso si existe una confirmación para la solicitud.
        if stored_policy == PermissionPolicy.DENY:
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.DENIED,
                    reason=(
                        "La herramienta está denegada "
                        "explícitamente."
                    ),
                    policy=stored_policy,
                ),
                confirmed=confirmed,
            )

        # Este valor solo debe ser proporcionado internamente por
        # el runtime después de consumir una confirmación válida.
        if confirmed:
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.ALLOWED,
                    reason=(
                        "El usuario confirmó esta ejecución "
                        "específica."
                    ),
                    policy=stored_policy,
                ),
                confirmed=True,
            )

        if (
            contract.confirmation_mode
            == ConfirmationMode.ALWAYS
        ):
            return self._finalize(
                contract,
                PermissionDecision(
                    status=(
                        PermissionDecisionStatus
                        .CONFIRMATION_REQUIRED
                    ),
                    reason=(
                        "Esta herramienta requiere "
                        "confirmación en cada uso."
                    ),
                    policy=stored_policy,
                ),
                confirmed=confirmed,
            )

        if key in self._session_permissions:
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.ALLOWED,
                    reason=(
                        "La herramienta está permitida durante "
                        "la sesión actual."
                    ),
                    policy=PermissionPolicy.ALLOW_SESSION,
                ),
                confirmed=confirmed,
            )

        if (
            stored_policy
            == PermissionPolicy.ALLOW_ALWAYS
        ):
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.ALLOWED,
                    reason=(
                        "La herramienta tiene permiso "
                        "persistente."
                    ),
                    policy=stored_policy,
                ),
                confirmed=confirmed,
            )

        if stored_policy in {
            PermissionPolicy.ASK,
            PermissionPolicy.ALLOW_SESSION,
        }:
            return self._finalize(
                contract,
                PermissionDecision(
                    status=(
                        PermissionDecisionStatus
                        .CONFIRMATION_REQUIRED
                    ),
                    reason=(
                        "La herramienta necesita autorización "
                        "del usuario."
                    ),
                    policy=stored_policy,
                ),
                confirmed=confirmed,
            )

        if (
            contract.confirmation_mode
            == ConfirmationMode.NEVER
        ):
            return self._finalize(
                contract,
                PermissionDecision(
                    status=PermissionDecisionStatus.ALLOWED,
                    reason=(
                        "El contrato permite esta operación "
                        "sin confirmación."
                    ),
                ),
                confirmed=confirmed,
            )

        return self._finalize(
            contract,
            PermissionDecision(
                status=(
                    PermissionDecisionStatus
                    .CONFIRMATION_REQUIRED
                ),
                reason=(
                    "No existe un permiso previo para esta "
                    "herramienta."
                ),
            ),
            confirmed=confirmed,
        )

    def _finalize(
        self,
        contract: ToolContract,
        decision: PermissionDecision,
        *,
        confirmed: bool = False,
    ) -> PermissionDecision:
        details = {
            "tool_name": contract.name,
            "capability": contract.capability,
            "action": contract.action,
            "risk_level": contract.risk_level.value,
            "decision": decision.status.value,
            "policy": (
                decision.policy.value
                if decision.policy is not None
                else None
            ),
            "confirmed": confirmed,
        }

        try:
            self._audit_writer(
                "permission.evaluated",
                "success",
                "permission_engine",
                details,
            )
        except Exception:
            return PermissionDecision(
                status=PermissionDecisionStatus.DENIED,
                reason=(
                    "No fue posible registrar la decisión en "
                    "la auditoría. La herramienta fue "
                    "bloqueada."
                ),
            )

        return decision


permission_engine = PermissionEngine()