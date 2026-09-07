from datetime import datetime
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


TOOL_NAME_PATTERN = r"^[a-z][a-z0-9]*(?:\.[a-z][a-z0-9_]*)+$"


class ToolRiskLevel(str, Enum):
    READ_ONLY = "read_only"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ConfirmationMode(str, Enum):
    NEVER = "never"
    IF_NOT_ALLOWED = "if_not_allowed"
    ALWAYS = "always"


class ToolAvailability(str, Enum):
    CONTRACT_ONLY = "contract_only"
    AVAILABLE = "available"
    DISABLED = "disabled"


class ToolContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(pattern=TOOL_NAME_PATTERN)
    display_name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")

    capability: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=80)

    risk_level: ToolRiskLevel
    confirmation_mode: ConfirmationMode
    availability: ToolAvailability

    timeout_seconds: int = Field(ge=1, le=300)
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]

    @model_validator(mode="after")
    def validate_security_rules(self) -> "ToolContract":
        if (
            self.risk_level == ToolRiskLevel.HIGH
            and self.confirmation_mode != ConfirmationMode.ALWAYS
        ):
            raise ValueError(
                "Una herramienta de riesgo alto siempre requiere confirmación"
            )

        return self


class ToolCallProposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: UUID = Field(default_factory=uuid4)
    tool_name: str = Field(pattern=TOOL_NAME_PATTERN)
    arguments: dict[str, Any]
    requested_by: Literal["user", "model", "system"]
    created_at: datetime


class ToolExecutionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: UUID
    tool_name: str = Field(pattern=TOOL_NAME_PATTERN)
    status: Literal["success", "failure", "cancelled"]
    summary: str = Field(min_length=1, max_length=500)
    data: dict[str, Any] | None = None
    started_at: datetime
    completed_at: datetime