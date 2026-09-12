from collections.abc import Callable, Mapping
from enum import Enum
from typing import Any
from uuid import UUID

from jsonschema import Draft202012Validator
from jsonschema.exceptions import (
    SchemaError,
    ValidationError,
)
from pydantic import BaseModel, ConfigDict, Field

from .database import record_audit_event
from .permissions import (
    PermissionDecision,
    PermissionDecisionStatus,
    PermissionEngine,
    permission_engine,
)
from .tools.contracts import (
    TOOL_NAME_PATTERN,
    ToolAvailability,
    ToolCallProposal,
)
from .tools.registry import (
    ToolRegistry,
    tool_registry,
)


class ToolSupervisionStatus(str, Enum):
    READY = "ready"
    CONFIRMATION_REQUIRED = "confirmation_required"
    REJECTED = "rejected"


class ToolSupervisionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: UUID
    tool_name: str = Field(pattern=TOOL_NAME_PATTERN)
    status: ToolSupervisionStatus
    reason: str = Field(
        min_length=1,
        max_length=500,
    )
    permission_decision: PermissionDecision | None = None


AuditWriter = Callable[
    [str, str, str, Mapping[str, Any] | None],
    None,
]


class ToolSupervisor:
    def __init__(
        self,
        registry: ToolRegistry = tool_registry,
        permission_engine: PermissionEngine = permission_engine,
        audit_writer: AuditWriter = record_audit_event,
    ) -> None:
        self._registry = registry
        self._permission_engine = permission_engine
        self._audit_writer = audit_writer

    def supervise(
        self,
        proposal: ToolCallProposal,
        *,
        confirmed: bool = False,
    ) -> ToolSupervisionResult:
        contract = self._registry.get(
            proposal.tool_name
        )

        if contract is None:
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=(
                        "La herramienta solicitada no está "
                        "registrada."
                    ),
                ),
                confirmed=confirmed,
            )

        if (
            contract.availability
            == ToolAvailability.DISABLED
        ):
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=(
                        "La herramienta está deshabilitada."
                    ),
                ),
                confirmed=confirmed,
            )

        if (
            contract.availability
            == ToolAvailability.CONTRACT_ONLY
        ):
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=(
                        "El contrato de la herramienta está "
                        "definido, pero su ejecución todavía "
                        "no está habilitada."
                    ),
                ),
                confirmed=confirmed,
            )

        try:
            Draft202012Validator.check_schema(
                contract.input_schema
            )
            Draft202012Validator(
                contract.input_schema
            ).validate(proposal.arguments)
        except SchemaError:
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=(
                        "El contrato contiene un esquema de "
                        "entrada inválido."
                    ),
                ),
                confirmed=confirmed,
            )
        except ValidationError:
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=(
                        "Los argumentos no cumplen el contrato "
                        "de la herramienta."
                    ),
                ),
                confirmed=confirmed,
            )

        permission_decision = (
            self._permission_engine.evaluate(
                contract,
                confirmed=confirmed,
            )
        )

        if (
            permission_decision.status
            == PermissionDecisionStatus.DENIED
        ):
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=ToolSupervisionStatus.REJECTED,
                    reason=permission_decision.reason,
                    permission_decision=(
                        permission_decision
                    ),
                ),
                confirmed=confirmed,
            )

        if (
            permission_decision.status
            == PermissionDecisionStatus
            .CONFIRMATION_REQUIRED
        ):
            return self._finalize(
                proposal,
                ToolSupervisionResult(
                    request_id=proposal.request_id,
                    tool_name=proposal.tool_name,
                    status=(
                        ToolSupervisionStatus
                        .CONFIRMATION_REQUIRED
                    ),
                    reason=permission_decision.reason,
                    permission_decision=(
                        permission_decision
                    ),
                ),
                confirmed=confirmed,
            )

        return self._finalize(
            proposal,
            ToolSupervisionResult(
                request_id=proposal.request_id,
                tool_name=proposal.tool_name,
                status=ToolSupervisionStatus.READY,
                reason=(
                    "La propuesta está validada y preparada "
                    "para un ejecutor."
                ),
                permission_decision=permission_decision,
            ),
            confirmed=confirmed,
        )

    def _finalize(
        self,
        proposal: ToolCallProposal,
        result: ToolSupervisionResult,
        *,
        confirmed: bool = False,
    ) -> ToolSupervisionResult:
        try:
            self._audit_writer(
                "tool.supervised",
                "success",
                "tool_supervisor",
                {
                    "request_id": str(
                        proposal.request_id
                    ),
                    "tool_name": proposal.tool_name,
                    "requested_by": (
                        proposal.requested_by
                    ),
                    "status": result.status.value,
                    "confirmed": confirmed,
                },
            )
        except Exception:
            return ToolSupervisionResult(
                request_id=proposal.request_id,
                tool_name=proposal.tool_name,
                status=ToolSupervisionStatus.REJECTED,
                reason=(
                    "No fue posible registrar la supervisión. "
                    "La propuesta fue bloqueada por seguridad."
                ),
                permission_decision=(
                    result.permission_decision
                ),
            )

        return result


tool_supervisor = ToolSupervisor()