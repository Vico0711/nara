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

MemoryLifecycleEventType = Literal[
    "deactivated",
    "restored",
]

MemoryCreatedBy = Literal[
    "user",
    "nara",
    "system",
]

MemoryRetrievalMethod = Literal[
    "lexical",
    "vector",
    "hybrid",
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

class MemoryVersionRecord(TypedDict):
    memory_id: str
    version_number: int
    summary: str
    content: str
    change_kind: MemoryChangeKind
    change_reason: str | None
    created_by: MemoryCreatedBy
    created_at: str

class MemoryLifecycleEventRecord(TypedDict):
    event_id: str
    memory_id: str
    event_type: MemoryLifecycleEventType
    reason: str
    created_by: MemoryCreatedBy
    created_at: str

class MemoryRetrievalResult(TypedDict):
    memory: MemoryRecord
    relevance_score: float
    matched_terms: list[str]
    retrieval_method: MemoryRetrievalMethod
    vector_similarity: float | None

class MemoryEmbeddingRecord(TypedDict):
    memory_id: str
    version_number: int
    provider: str
    model: str
    dimensions: int
    vector: tuple[float, ...]
    content_hash: str
    created_at: str