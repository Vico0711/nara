import asyncio
from collections.abc import Iterator
from datetime import datetime, timezone

import pytest

from app import database
from app.confirmations import ToolConfirmationStore
from app.memory.embedding_store import (
    get_memory_embedding,
)
from app.memory.indexing import MemoryIndexingService
from app.memory.store import list_memory_records
from app.permissions import PermissionEngine
from app.supervisor import ToolSupervisor
from app.tools import memory_remember as memory_remember_module

from app.tools.builtin import (
    MEMORY_REMEMBER_TOOL_NAME,
)
from app.tools.contracts import ToolCallProposal
from app.tools.memory_remember import (
    execute_memory_remember,
    verify_memory_remember,
)
from app.tools.registry import (
    ToolRegistry,
    tool_registry,
)
from app.tools.runtime import (
    ToolExecutorRegistry,
    ToolRunStatus,
    ToolRuntime,
    ToolVerifierRegistry,
)


class FakeEmbeddingClient:
    model = "memory-confirmation-test"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)

        return (
            0.1,
            0.2,
            0.3,
        )


def build_arguments() -> dict:
    return {
        "memory_type": "semantic",
        "summary": "Preferencia visual",
        "content": (
            "Adrián prefiere interfaces oscuras."
        ),
        "sensitivity": "standard",
        "topic": "Interfaz",
    }


def build_proposal() -> ToolCallProposal:
    return ToolCallProposal(
        tool_name=MEMORY_REMEMBER_TOOL_NAME,
        arguments=build_arguments(),
        requested_by="user",
        created_at=datetime.now(timezone.utc),
    )


def build_runtime() -> ToolRuntime:
    contract = tool_registry.get(
        MEMORY_REMEMBER_TOOL_NAME
    )

    assert contract is not None

    registry = ToolRegistry()
    registry.register(contract)

    permissions = PermissionEngine(
        policy_reader=(
            lambda _capability, _action: None
        ),
        audit_writer=(
            lambda _type, _outcome, _source, _details: (
                None
            )
        ),
    )

    supervisor = ToolSupervisor(
        registry=registry,
        permission_engine=permissions,
        audit_writer=(
            lambda _type, _outcome, _source, _details: (
                None
            )
        ),
    )

    executors = ToolExecutorRegistry()
    executors.register(
        MEMORY_REMEMBER_TOOL_NAME,
        execute_memory_remember,
    )

    verifiers = ToolVerifierRegistry()
    verifiers.register(
        MEMORY_REMEMBER_TOOL_NAME,
        verify_memory_remember,
    )

    return ToolRuntime(
        registry=registry,
        supervisor=supervisor,
        executors=executors,
        verifiers=verifiers,
        confirmation_store=ToolConfirmationStore(),
        audit_writer=(
            lambda _type, _outcome, _source, _details: (
                None
            )
        ),
    )


@pytest.fixture
def memory_confirmation_environment(
    tmp_path,
    monkeypatch,
) -> Iterator[
    tuple[
        ToolRuntime,
        FakeEmbeddingClient,
    ]
]:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-memory-confirmation-test.db",
    )

    database.initialize_database()

    embedding_client = FakeEmbeddingClient()

    indexing_service = MemoryIndexingService(
        embedding_client,
        provider="ollama",
    )

    monkeypatch.setattr(
        memory_remember_module,
        "memory_indexing_service",
        indexing_service,
    )

    yield (
        build_runtime(),
        embedding_client,
    )


def get_stored_memories() -> list:
    return list_memory_records(
        active_only=False,
        include_expired=True,
    )


def test_does_not_persist_before_confirmation(
    memory_confirmation_environment,
) -> None:
    runtime, embedding_client = (
        memory_confirmation_environment
    )
    proposal = build_proposal()

    result = asyncio.run(
        runtime.run(proposal)
    )

    assert (
        result.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )
    assert result.data is None
    assert result.verification is None
    assert result.confirmation_expires_at is not None

    assert get_stored_memories() == []
    assert embedding_client.calls == []


def test_rejection_does_not_persist_memory(
    memory_confirmation_environment,
) -> None:
    runtime, embedding_client = (
        memory_confirmation_environment
    )
    proposal = build_proposal()

    pending_result = asyncio.run(
        runtime.run(proposal)
    )

    assert (
        pending_result.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )

    rejected_result = asyncio.run(
        runtime.resolve_confirmation(
            proposal.request_id,
            approved=False,
        )
    )

    assert (
        rejected_result.status
        == ToolRunStatus.CANCELLED
    )
    assert rejected_result.data is None
    assert rejected_result.verification is None

    assert get_stored_memories() == []
    assert embedding_client.calls == []


def test_approval_persists_verified_memory(
    memory_confirmation_environment,
) -> None:
    runtime, embedding_client = (
        memory_confirmation_environment
    )
    proposal = build_proposal()

    pending_result = asyncio.run(
        runtime.run(proposal)
    )

    assert (
        pending_result.status
        == ToolRunStatus.CONFIRMATION_REQUIRED
    )
    assert get_stored_memories() == []
    assert embedding_client.calls == []

    approved_result = asyncio.run(
        runtime.resolve_confirmation(
            proposal.request_id,
            approved=True,
        )
    )

    assert (
        approved_result.status
        == ToolRunStatus.SUCCESS
    )
    assert approved_result.data is not None
    assert approved_result.verification is not None
    assert approved_result.verification.passed is True

    assert approved_result.data[
        "confirmation_status"
    ] == "confirmed"
    assert approved_result.data[
        "scope_type"
    ] == "personal"
    assert approved_result.data[
        "project_id"
    ] is None
    assert approved_result.data[
        "indexing_status"
    ] == "indexed"
    assert approved_result.data[
        "embedding_available"
    ] is True
    assert approved_result.data[
        "embedding_dimensions"
    ] == 3

    memories = get_stored_memories()

    assert len(memories) == 1

    stored_memory = memories[0]

    assert (
        stored_memory["memory_id"]
        == approved_result.data["memory_id"]
    )
    assert stored_memory["summary"] == (
        "Preferencia visual"
    )
    assert stored_memory["content"] == (
        "Adrián prefiere interfaces oscuras."
    )
    assert (
        stored_memory["confirmation_status"]
        == "confirmed"
    )

    embedding = get_memory_embedding(
        memory_id=stored_memory["memory_id"],
        version_number=(
            stored_memory["current_version"]
        ),
        provider=approved_result.data[
            "embedding_provider"
        ],
        model=approved_result.data[
            "embedding_model"
        ],
    )

    assert embedding is not None
    assert embedding["dimensions"] == 3
    assert len(embedding_client.calls) == 1