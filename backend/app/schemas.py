from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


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


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        message = value.strip()

        if not message:
            raise ValueError("El mensaje no puede estar vacío")

        return message


class ChatResponse(BaseModel):
    reply: str
    model: str
    duration_ms: int | None = None