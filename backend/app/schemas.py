from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class HealthResponse(BaseModel):
    service: str
    display_name: str
    version: str
    status: Literal["online"]
    timestamp: datetime


class OllamaStatusResponse(BaseModel):
    service: Literal["ollama"]
    online: bool
    model: str
    model_available: bool

class LifecycleStatusResponse(BaseModel):
    state: Literal["active", "resting"]
    active_operation_count: int = Field(ge=0)
    active_tool_run_count: int = Field(ge=0)
    pending_confirmation_count: int = Field(ge=0)
    is_busy: bool
    can_rest: bool
    can_shutdown: bool

class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        content = value.strip()

        if not content:
            raise ValueError("El contenido no puede estar vacío")

        return content


class ChatRequest(BaseModel):
    messages: list[ConversationMessage] = Field(
        min_length=1,
        max_length=12,
    )

    @model_validator(mode="after")
    def validate_conversation(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("El último mensaje debe pertenecer al usuario")

        total_characters = sum(
            len(message.content) for message in self.messages
        )

        if total_characters > 12_000:
            raise ValueError(
                "El contexto completo no puede superar 12000 caracteres"
            )

        return self

class ToolConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool = Field(strict=True)

class ChatToolActivity(BaseModel):
    tool_name: str
    status: Literal[
        "success",
        "failure",
        "cancelled",
        "confirmation_required",
        "rejected",
    ]
    verified: bool
    summary: str
    request_id: UUID | None = None
    confirmation_expires_at: datetime | None = None
class ChatResponse(BaseModel):
    reply: str
    model: str
    duration_ms: int | None = None
    tool_activity: ChatToolActivity | None = None
    lifecycle_action: (
        Literal["enter_rest"] | None
    ) = None
class DatabaseStatusResponse(BaseModel):
    service: Literal["sqlite"]
    online: bool
    schema_version: int
    audit_event_count: int
    location: Literal["local_app_data"]