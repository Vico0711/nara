from datetime import datetime

from .. import database
from .models import (
    MemoryConfirmationStatus,
    MemoryCreatedBy,
    MemoryLifecycleEventRecord,
    MemoryRecord,
    MemoryScopeType,
    MemorySensitivity,
    MemoryType,
    MemoryVersionRecord,
)
from .errors import MemoryNotFoundError
from .lifecycle import (
    deactivate_memory_record,
    list_memory_lifecycle_events,
    restore_memory_record,
)
from .revisions import (
    correct_memory_record,
    list_memory_versions,
)
from .store import (
    MAX_MEMORY_LIST_LIMIT,
    create_memory_record,
    get_memory_record,
    list_memory_records,
)


MAX_PROJECT_CONTEXT_ID_LENGTH = 128


def _resolve_project_context_id(
    project_context_id: str | None,
) -> str | None:
    if project_context_id is None:
        return None

    if not isinstance(project_context_id, str):
        raise ValueError(
            "project_context_id debe ser texto "
            "o nulo."
        )

    normalized_project_id = (
        project_context_id.strip()
    )

    if not (
        1
        <= len(normalized_project_id)
        <= MAX_PROJECT_CONTEXT_ID_LENGTH
    ):
        raise ValueError(
            "project_context_id no es válido."
        )

    project = database.get_project_record(
        normalized_project_id
    )

    if (
        project is None
        or not project["is_active"]
    ):
        raise ValueError(
            "El contexto de proyecto no existe "
            "o no está activo."
        )

    return str(project["project_id"])


def _normalize_creation_scope(
    scope_type: MemoryScopeType | str,
) -> str:
    if not isinstance(scope_type, str):
        raise ValueError(
            "scope_type debe ser texto."
        )

    normalized_scope = scope_type.strip().lower()

    if normalized_scope not in {
        "global",
        "personal",
        "project",
    }:
        raise ValueError(
            "scope_type debe ser global, personal "
            "o project."
        )

    return normalized_scope


def create_contextual_memory_record(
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
    sensitivity: MemorySensitivity | str = "standard",
    confirmation_status:
        MemoryConfirmationStatus | str = "not_required",
    expires_at: datetime | None = None,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    normalized_project_context_id = (
        _resolve_project_context_id(
            project_context_id
        )
    )

    normalized_scope = _normalize_creation_scope(
        scope_type
    )

    if (
        normalized_scope == "project"
        and normalized_project_context_id is None
    ):
        raise ValueError(
            "Para crear una memoria de proyecto "
            "se requiere un contexto de proyecto "
            "activo."
        )

    target_project_id = (
        normalized_project_context_id
        if normalized_scope == "project"
        else None
    )

    return create_memory_record(
        memory_type=memory_type,
        scope_type=normalized_scope,
        project_id=target_project_id,
        summary=summary,
        content=content,
        source_type=source_type,
        topic=topic,
        source_reference=source_reference,
        confidence=confidence,
        sensitivity=sensitivity,
        confirmation_status=confirmation_status,
        expires_at=expires_at,
        created_by=created_by,
    )


def get_contextual_memory_record(
    memory_id: str,
    *,
    project_context_id: str | None = None,
    active_only: bool = True,
    include_expired: bool = False,
) -> MemoryRecord | None:
    normalized_project_context_id = (
        _resolve_project_context_id(
            project_context_id
        )
    )

    memory = get_memory_record(
        memory_id,
        active_only=active_only,
        include_expired=include_expired,
    )

    if memory is None:
        return None

    if memory["scope_type"] != "project":
        return memory

    if (
        normalized_project_context_id is None
        or memory["project_id"]
        != normalized_project_context_id
    ):
        return None

    return memory


def list_contextual_memory_records(
    *,
    project_context_id: str | None = None,
    memory_type: MemoryType | str | None = None,
    topic: str | None = None,
    sensitivity: MemorySensitivity | str | None = None,
    active_only: bool = True,
    include_expired: bool = False,
    limit: int = 50,
) -> list[MemoryRecord]:
    normalized_project_context_id = (
        _resolve_project_context_id(
            project_context_id
        )
    )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_MEMORY_LIST_LIMIT
    ):
        raise ValueError(
            "limit debe ser un entero entre 1 y 100."
        )

    def list_scope(
        scope_type: MemoryScopeType,
        *,
        project_id: str | None = None,
    ) -> list[MemoryRecord]:
        return list_memory_records(
            memory_type=memory_type,
            scope_type=scope_type,
            project_id=project_id,
            topic=topic,
            sensitivity=sensitivity,
            active_only=active_only,
            include_expired=include_expired,
            limit=limit,
        )

    memories = [
        *list_scope("global"),
        *list_scope("personal"),
    ]

    if normalized_project_context_id is not None:
        memories.extend(
            list_scope(
                "project",
                project_id=(
                    normalized_project_context_id
                ),
            )
        )

    # Los ordenamientos son estables. Aplicados en este
    # orden reproducen el criterio utilizado por store.py:
    # updated_at DESC, created_at DESC, memory_id ASC.
    memories.sort(
        key=lambda memory: memory["memory_id"]
    )
    memories.sort(
        key=lambda memory: memory["created_at"],
        reverse=True,
    )
    memories.sort(
        key=lambda memory: memory["updated_at"],
        reverse=True,
    )

    return memories[:limit]

def _require_contextual_memory_access(
    memory_id: str,
    *,
    project_context_id: str | None,
) -> MemoryRecord:
    memory = get_contextual_memory_record(
        memory_id,
        project_context_id=project_context_id,
        active_only=False,
        include_expired=True,
    )

    if memory is None:
        raise MemoryNotFoundError(
            "La memoria no existe o no está "
            "disponible en el contexto actual."
        )

    return memory


def correct_contextual_memory_record(
    memory_id: str,
    *,
    reason: str,
    project_context_id: str | None = None,
    summary: str | None = None,
    content: str | None = None,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    _require_contextual_memory_access(
        memory_id,
        project_context_id=project_context_id,
    )

    return correct_memory_record(
        memory_id,
        summary=summary,
        content=content,
        reason=reason,
        created_by=created_by,
    )


def deactivate_contextual_memory_record(
    memory_id: str,
    *,
    reason: str,
    project_context_id: str | None = None,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    _require_contextual_memory_access(
        memory_id,
        project_context_id=project_context_id,
    )

    return deactivate_memory_record(
        memory_id,
        reason=reason,
        created_by=created_by,
    )


def restore_contextual_memory_record(
    memory_id: str,
    *,
    reason: str,
    project_context_id: str | None = None,
    created_by: MemoryCreatedBy | str = "user",
) -> MemoryRecord:
    _require_contextual_memory_access(
        memory_id,
        project_context_id=project_context_id,
    )

    return restore_memory_record(
        memory_id,
        reason=reason,
        created_by=created_by,
    )


def list_contextual_memory_versions(
    memory_id: str,
    *,
    project_context_id: str | None = None,
    limit: int = 50,
) -> list[MemoryVersionRecord]:
    _require_contextual_memory_access(
        memory_id,
        project_context_id=project_context_id,
    )

    return list_memory_versions(
        memory_id,
        limit=limit,
    )


def list_contextual_memory_lifecycle_events(
    memory_id: str,
    *,
    project_context_id: str | None = None,
    limit: int = 50,
) -> list[MemoryLifecycleEventRecord]:
    _require_contextual_memory_access(
        memory_id,
        project_context_id=project_context_id,
    )

    return list_memory_lifecycle_events(
        memory_id,
        limit=limit,
    )