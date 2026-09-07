import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from pydantic import BaseModel, ConfigDict, Field

from ..database import record_audit_event
from ..supervisor import (
    ToolSupervisionStatus,
    ToolSupervisor,
    tool_supervisor,
)
from .contracts import (
    TOOL_NAME_PATTERN,
    ToolCallProposal,
)
from .registry import ToolRegistry, tool_registry


class VerificationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    passed: bool
    summary: str = Field(min_length=1, max_length=500)
    evidence: dict[str, Any] = Field(default_factory=dict)


class ToolRunStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    CANCELLED = "cancelled"
    CONFIRMATION_REQUIRED = "confirmation_required"
    REJECTED = "rejected"


class ToolRunResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: UUID
    tool_name: str = Field(pattern=TOOL_NAME_PATTERN)
    status: ToolRunStatus
    summary: str = Field(min_length=1, max_length=500)
    data: dict[str, Any] | None = None
    verification: VerificationResult | None = None
    started_at: datetime
    completed_at: datetime


ToolExecutor = Callable[
    [dict[str, Any]],
    Awaitable[dict[str, Any]],
]

ToolVerifier = Callable[
    [dict[str, Any], dict[str, Any]],
    Awaitable[VerificationResult],
]

AuditWriter = Callable[
    [str, str, str, Mapping[str, Any] | None],
    None,
]


class ToolExecutorRegistry:
    def __init__(self) -> None:
        self._executors: dict[str, ToolExecutor] = {}

    def register(
        self,
        tool_name: str,
        executor: ToolExecutor,
    ) -> None:
        if tool_name in self._executors:
            raise ValueError(
                f"El ejecutor de '{tool_name}' ya está registrado"
            )

        self._executors[tool_name] = executor

    def get(self, tool_name: str) -> ToolExecutor | None:
        return self._executors.get(tool_name)


class ToolVerifierRegistry:
    def __init__(self) -> None:
        self._verifiers: dict[str, ToolVerifier] = {}

    def register(
        self,
        tool_name: str,
        verifier: ToolVerifier,
    ) -> None:
        if tool_name in self._verifiers:
            raise ValueError(
                f"El verificador de '{tool_name}' ya está registrado"
            )

        self._verifiers[tool_name] = verifier

    def get(self, tool_name: str) -> ToolVerifier | None:
        return self._verifiers.get(tool_name)


class ToolRuntime:
    def __init__(
        self,
        registry: ToolRegistry,
        supervisor: ToolSupervisor,
        executors: ToolExecutorRegistry,
        verifiers: ToolVerifierRegistry,
        audit_writer: AuditWriter = record_audit_event,
    ) -> None:
        self._registry = registry
        self._supervisor = supervisor
        self._executors = executors
        self._verifiers = verifiers
        self._audit_writer = audit_writer

    async def run(
        self,
        proposal: ToolCallProposal,
    ) -> ToolRunResult:
        started_at = datetime.now(timezone.utc)
        supervision = self._supervisor.supervise(proposal)

        if supervision.status == ToolSupervisionStatus.REJECTED:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.REJECTED,
                    supervision.reason,
                    started_at,
                ),
            )

        if (
            supervision.status
            == ToolSupervisionStatus.CONFIRMATION_REQUIRED
        ):
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.CONFIRMATION_REQUIRED,
                    supervision.reason,
                    started_at,
                ),
            )

        contract = self._registry.get(proposal.tool_name)

        if contract is None:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.REJECTED,
                    "La herramienta dejó de estar registrada.",
                    started_at,
                ),
            )

        executor = self._executors.get(proposal.tool_name)

        if executor is None:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "La herramienta no tiene un ejecutor registrado.",
                    started_at,
                ),
            )

        verifier = self._verifiers.get(proposal.tool_name)

        if verifier is None:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "La herramienta no tiene un verificador registrado.",
                    started_at,
                ),
            )

        try:
            output = await asyncio.wait_for(
                executor(proposal.arguments),
                timeout=contract.timeout_seconds,
            )
        except TimeoutError:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "La herramienta superó su tiempo máximo.",
                    started_at,
                ),
            )
        except Exception:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "La herramienta produjo un error controlado.",
                    started_at,
                ),
            )

        try:
            Draft202012Validator.check_schema(
                contract.output_schema
            )
            Draft202012Validator(
                contract.output_schema
            ).validate(output)
        except (SchemaError, ValidationError):
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    (
                        "El resultado no cumple el contrato "
                        "de salida."
                    ),
                    started_at,
                ),
            )

        try:
            verification = await asyncio.wait_for(
                verifier(proposal.arguments, output),
                timeout=contract.timeout_seconds,
            )
        except TimeoutError:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "La verificación superó su tiempo máximo.",
                    started_at,
                ),
            )
        except Exception:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    "No fue posible verificar el resultado.",
                    started_at,
                ),
            )

        if not verification.passed:
            return self._finalize(
                proposal,
                self._result(
                    proposal,
                    ToolRunStatus.FAILURE,
                    verification.summary,
                    started_at,
                    verification=verification,
                ),
            )

        return self._finalize(
            proposal,
            self._result(
                proposal,
                ToolRunStatus.SUCCESS,
                "La herramienta terminó y su resultado fue verificado.",
                started_at,
                data=output,
                verification=verification,
            ),
        )

    def _result(
        self,
        proposal: ToolCallProposal,
        status: ToolRunStatus,
        summary: str,
        started_at: datetime,
        *,
        data: dict[str, Any] | None = None,
        verification: VerificationResult | None = None,
    ) -> ToolRunResult:
        return ToolRunResult(
            request_id=proposal.request_id,
            tool_name=proposal.tool_name,
            status=status,
            summary=summary,
            data=data,
            verification=verification,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
        )

    def _finalize(
        self,
        proposal: ToolCallProposal,
        result: ToolRunResult,
    ) -> ToolRunResult:
        outcome = {
            ToolRunStatus.SUCCESS: "success",
            ToolRunStatus.FAILURE: "failure",
            ToolRunStatus.CANCELLED: "cancelled",
            ToolRunStatus.CONFIRMATION_REQUIRED: "cancelled",
            ToolRunStatus.REJECTED: "cancelled",
        }[result.status]

        try:
            self._audit_writer(
                "tool.runtime_completed",
                outcome,
                "tool_runtime",
                {
                    "request_id": str(proposal.request_id),
                    "tool_name": proposal.tool_name,
                    "requested_by": proposal.requested_by,
                    "status": result.status.value,
                    "verified": (
                        result.verification.passed
                        if result.verification is not None
                        else False
                    ),
                },
            )
        except Exception:
            return ToolRunResult(
                request_id=proposal.request_id,
                tool_name=proposal.tool_name,
                status=ToolRunStatus.FAILURE,
                summary=(
                    "No fue posible registrar el resultado. "
                    "La operación se considera fallida."
                ),
                started_at=result.started_at,
                completed_at=datetime.now(timezone.utc),
            )

        return result


tool_executor_registry = ToolExecutorRegistry()
tool_verifier_registry = ToolVerifierRegistry()

tool_runtime = ToolRuntime(
    registry=tool_registry,
    supervisor=tool_supervisor,
    executors=tool_executor_registry,
    verifiers=tool_verifier_registry,
)