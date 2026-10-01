from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Protocol

from .context import (
    correct_contextual_memory_record,
    create_contextual_memory_record,
)
from .embedding_store import (
    compute_embedding_content_hash,
    get_memory_embedding,
    save_memory_embedding,
)
from .models import (
    MemoryConfirmationStatus,
    MemoryCreatedBy,
    MemoryEmbeddingRecord,
    MemoryRecord,
    MemoryScopeType,
    MemorySensitivity,
    MemoryType,
)
from .ollama_embeddings import (
    OllamaEmbeddingError,
    ollama_embedding_client,
)

from .store import list_memory_records




MemoryIndexingStatus = Literal[
    "indexed",
    "already_current",
    "skipped",
    "unavailable",
]


class MemoryEmbeddingClient(Protocol):
    @property
    def model(self) -> str:
        ...

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        ...


@dataclass(frozen=True, slots=True)
class MemoryIndexingOutcome:
    memory: MemoryRecord
    status: MemoryIndexingStatus
    embedding: MemoryEmbeddingRecord | None
    detail: str | None

@dataclass(frozen=True, slots=True)
class MemoryReindexingFailure:
    memory_id: str
    error_type: str
    detail: str


@dataclass(frozen=True, slots=True)
class MemoryReindexingReport:
    reviewed: int
    indexed: int
    already_current: int
    skipped: int
    failed: int
    failures: tuple[
        MemoryReindexingFailure,
        ...,
    ]

def build_memory_embedding_text(
    memory: MemoryRecord,
) -> str:
    parts = [
        f"Tipo: {memory['memory_type']}",
    ]

    if memory["topic"] is not None:
        parts.append(
            f"Tema: {memory['topic']}"
        )

    parts.extend(
        (
            f"Resumen: {memory['summary']}",
            f"Contenido: {memory['content']}",
        )
    )

    return "\n".join(parts)


def _memory_is_expired(
    memory: MemoryRecord,
) -> bool:
    expires_at = memory["expires_at"]

    if expires_at is None:
        return False

    try:
        expiration = datetime.fromisoformat(
            expires_at
        )
    except ValueError as error:
        raise RuntimeError(
            "La memoria contiene una fecha de "
            "expiración inválida."
        ) from error

    if (
        expiration.tzinfo is None
        or expiration.utcoffset() is None
    ):
        raise RuntimeError(
            "La memoria contiene una fecha de "
            "expiración sin zona horaria."
        )

    return expiration.astimezone(
        timezone.utc
    ) <= datetime.now(timezone.utc)


class MemoryIndexingService:
    def __init__(
        self,
        embedding_client: MemoryEmbeddingClient,
        *,
        provider: str = "ollama",
    ) -> None:
        self._embedding_client = embedding_client
        self._provider = provider

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def model(self) -> str:
        return self._embedding_client.model

    async def index_memory(
        self,
        memory: MemoryRecord,
    ) -> MemoryIndexingOutcome:
        if memory["memory_type"] not in {
            "semantic",
            "episodic",
        }:
            return MemoryIndexingOutcome(
                memory=memory,
                status="skipped",
                embedding=None,
                detail="unsupported_memory_type",
            )

        if not memory["is_active"]:
            return MemoryIndexingOutcome(
                memory=memory,
                status="skipped",
                embedding=None,
                detail="inactive_memory",
            )

        if _memory_is_expired(memory):
            return MemoryIndexingOutcome(
                memory=memory,
                status="skipped",
                embedding=None,
                detail="expired_memory",
            )

        source_text = (
            build_memory_embedding_text(memory)
        )

        expected_hash = (
            compute_embedding_content_hash(
                source_text
            )
        )

        existing_embedding = get_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=(
                memory["current_version"]
            ),
            provider=self._provider,
            model=self.model,
        )

        if (
            existing_embedding is not None
            and existing_embedding[
                "content_hash"
            ]
            == expected_hash
        ):
            return MemoryIndexingOutcome(
                memory=memory,
                status="already_current",
                embedding=existing_embedding,
                detail=None,
            )

        try:
            vector = (
                await self._embedding_client.embed_text(
                    source_text
                )
            )
        except OllamaEmbeddingError as error:
            return MemoryIndexingOutcome(
                memory=memory,
                status="unavailable",
                embedding=None,
                detail=str(error),
            )

        embedding = save_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=(
                memory["current_version"]
            ),
            provider=self._provider,
            model=self.model,
            source_text=source_text,
            vector=vector,
        )

        return MemoryIndexingOutcome(
            memory=memory,
            status="indexed",
            embedding=embedding,
            detail=None,
        )

    async def reindex_existing_memories(
        self,
        *,
        batch_size: int = 50,
    ) -> MemoryReindexingReport:
        if (
            isinstance(batch_size, bool)
            or not isinstance(batch_size, int)
            or not 1 <= batch_size <= 100
        ):
            raise ValueError(
                "batch_size debe ser un entero "
                "entre 1 y 100."
            )

        reviewed = 0
        indexed = 0
        already_current = 0
        skipped = 0
        failed = 0

        failures: list[
            MemoryReindexingFailure
        ] = []

        for memory_type in (
            "semantic",
            "episodic",
        ):
            offset = 0

            while True:
                memories = list_memory_records(
                    memory_type=memory_type,
                    active_only=True,
                    include_expired=False,
                    limit=batch_size,
                    offset=offset,
                )

                if not memories:
                    break

                for memory in memories:
                    reviewed += 1

                    try:
                        outcome = await self.index_memory(
                            memory
                        )
                    except (
                        RuntimeError,
                        ValueError,
                    ) as error:
                        failed += 1

                        failures.append(
                            MemoryReindexingFailure(
                                memory_id=memory[
                                    "memory_id"
                                ],
                                error_type=type(
                                    error
                                ).__name__,
                                detail=(
                                    str(error)
                                    or (
                                        "La memoria no "
                                        "pudo indexarse."
                                    )
                                ),
                            )
                        )

                        continue

                    if outcome.status == "indexed":
                        indexed += 1
                        continue

                    if (
                        outcome.status
                        == "already_current"
                    ):
                        already_current += 1
                        continue

                    if outcome.status == "skipped":
                        skipped += 1
                        continue

                    failed += 1

                    failures.append(
                        MemoryReindexingFailure(
                            memory_id=memory[
                                "memory_id"
                            ],
                            error_type=(
                                "OllamaEmbeddingError"
                            ),
                            detail=(
                                outcome.detail
                                or (
                                    "El servicio de "
                                    "embeddings no está "
                                    "disponible."
                                )
                            ),
                        )
                    )

                offset += len(memories)

                if len(memories) < batch_size:
                    break

        return MemoryReindexingReport(
            reviewed=reviewed,
            indexed=indexed,
            already_current=already_current,
            skipped=skipped,
            failed=failed,
            failures=tuple(failures),
        )

    async def create_and_index_memory(
        self,
        *,
        memory_type: MemoryType | str,
        scope_type: MemoryScopeType | str,
        summary: str,
        content: str,
        source_type: str,
        project_context_id: str | None = None,
        topic: str | None = None,
        source_reference: str | None = None,
        confidence: float = 1.0,
        sensitivity:
            MemorySensitivity | str = "standard",
        confirmation_status:
            MemoryConfirmationStatus | str = (
                "not_required"
            ),
        expires_at: datetime | None = None,
        created_by:
            MemoryCreatedBy | str = "user",
    ) -> MemoryIndexingOutcome:
        memory = create_contextual_memory_record(
            memory_type=memory_type,
            scope_type=scope_type,
            summary=summary,
            content=content,
            source_type=source_type,
            project_context_id=(
                project_context_id
            ),
            topic=topic,
            source_reference=source_reference,
            confidence=confidence,
            sensitivity=sensitivity,
            confirmation_status=(
                confirmation_status
            ),
            expires_at=expires_at,
            created_by=created_by,
        )

        return await self.index_memory(memory)

    async def correct_and_index_memory(
        self,
        memory_id: str,
        *,
        reason: str,
        project_context_id: str | None = None,
        summary: str | None = None,
        content: str | None = None,
        created_by:
            MemoryCreatedBy | str = "user",
    ) -> MemoryIndexingOutcome:
        memory = correct_contextual_memory_record(
            memory_id,
            project_context_id=(
                project_context_id
            ),
            summary=summary,
            content=content,
            reason=reason,
            created_by=created_by,
        )

        return await self.index_memory(memory)


memory_indexing_service = MemoryIndexingService(
    ollama_embedding_client
)