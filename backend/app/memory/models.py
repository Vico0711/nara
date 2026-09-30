from typing import Literal, TypedDict


MemoryType = Literal[
    "semantic",
    "episodic",
    "procedural",
]

MemoryScopeType = Literal[
    "global",
    "personal",
    "project",
]

MemorySensitivity = Literal[
    "standard",
    "sensitive",
]

MemoryConfirmationStatus = Literal[
    "not_required",
    "confirmed",
]

MemoryChangeKind = Literal[
    "created",
    "corrected",
    "consolidated",
]

MemoryCreatedBy = Literal[
    "user",
    "nara",
    "system",
]


class MemoryRecord(TypedDict):
    memory_id: str
    memory_type: MemoryType
    scope_type: MemoryScopeType
    project_id: str | None
    topic: str | None
    source_type: str
    source_reference: str | None
    confidence: float
    sensitivity: MemorySensitivity
    confirmation_status: MemoryConfirmationStatus
    expires_at: str | None
    is_active: bool
    deactivated_at: str | None
    current_version: int
    created_at: str
    updated_at: str
    version_number: int
    summary: str
    content: str
    change_kind: MemoryChangeKind
    change_reason: str | None
    created_by: MemoryCreatedBy
    version_created_at: str