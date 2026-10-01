import asyncio
import pytest
from collections.abc import Iterator

from app import database
from app.memory.embedding_store import (
    save_memory_embedding,
)
from app.memory.ollama_embeddings import (
    OllamaEmbeddingError,
)
from app.memory.retrieval_service import (
    DeterministicMemoryRetrievalProvider,
    HybridMemoryRetrievalProvider,
    MemoryRetrievalService,
)
from app.memory.store import create_memory_record


class FakeQueryEmbeddingClient:
    model = "embedding-test"

    def __init__(
        self,
        vector: tuple[float, ...],
    ) -> None:
        self._vector = vector
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)
        return self._vector


class FailingQueryEmbeddingClient:
    model = "embedding-test"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed_text(
        self,
        text: str,
    ) -> tuple[float, ...]:
        self.calls.append(text)
        raise OllamaEmbeddingError(
            "Modelo no disponible."
        )


def build_hybrid_service(
    client: FakeQueryEmbeddingClient
    | FailingQueryEmbeddingClient,
) -> MemoryRetrievalService:
    deterministic_provider = (
        DeterministicMemoryRetrievalProvider()
    )

    hybrid_provider = (
        HybridMemoryRetrievalProvider(
            deterministic_provider,
            client,
            embedding_provider="ollama",
        )
    )

    return MemoryRetrievalService(
        hybrid_provider
    )


def test_retrieves_vector_only_semantic_match(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia sobre mascotas",
        content="Adrián siente afinidad por los gatos.",
        source_type="conversation",
    )

    save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Memoria vectorial",
        vector=(1.0, 0.0),
    )

    client = FakeQueryEmbeddingClient(
        (1.0, 0.0)
    )

    results = asyncio.run(
        build_hybrid_service(client).retrieve(
            "animales domésticos favoritos"
        )
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )
    assert (
        results[0]["retrieval_method"]
        == "vector"
    )
    assert results[0]["matched_terms"] == []
    assert results[0]["vector_similarity"] == 1.0
    assert client.calls == [
        "animales domésticos favoritos"
    ]


def test_falls_back_when_embedding_model_fails(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de editor",
        content="Adrián utiliza Visual Studio Code.",
        source_type="conversation",
    )

    save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Memoria vectorial",
        vector=(1.0, 0.0),
    )

    client = FailingQueryEmbeddingClient()

    results = asyncio.run(
        build_hybrid_service(client).retrieve(
            "preferencia editor"
        )
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )
    assert (
        results[0]["retrieval_method"]
        == "lexical"
    )
    assert results[0]["vector_similarity"] is None
    assert client.calls == [
        "preferencia editor"
    ]


def test_does_not_call_model_without_stored_embeddings(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Arquitectura de memoria",
        content="Contenido técnico.",
        source_type="development_session",
    )

    client = FakeQueryEmbeddingClient(
        (1.0, 0.0)
    )

    results = asyncio.run(
        build_hybrid_service(client).retrieve(
            "arquitectura memoria"
        )
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )
    assert (
        results[0]["retrieval_method"]
        == "lexical"
    )
    assert client.calls == []


def test_ignores_incompatible_vector_dimensions(
    isolated_memory_database,
) -> None:
    memory = create_memory_record(
        memory_type="semantic",
        scope_type="personal",
        summary="Preferencia de interfaz",
        content="Contenido visual.",
        source_type="conversation",
    )

    save_memory_embedding(
        memory_id=memory["memory_id"],
        version_number=1,
        provider="ollama",
        model="embedding-test",
        source_text="Memoria vectorial",
        vector=(1.0, 0.0, 0.0),
    )

    client = FakeQueryEmbeddingClient(
        (1.0, 0.0)
    )

    results = asyncio.run(
        build_hybrid_service(client).retrieve(
            "preferencia interfaz"
        )
    )

    assert len(results) == 1
    assert (
        results[0]["memory"]["memory_id"]
        == memory["memory_id"]
    )
    assert (
        results[0]["retrieval_method"]
        == "lexical"
    )
    assert results[0]["vector_similarity"] is None


def test_hybrid_retrieval_respects_project_context(
    isolated_memory_database,
) -> None:
    first_project = database.create_project_record(
        name="NARA",
        root_id="desktop",
        relative_path="nara",
    )

    second_project = database.create_project_record(
        name="Finanzas",
        root_id="desktop",
        relative_path="finanzas",
    )

    first_memory = create_memory_record(
        memory_type="semantic",
        scope_type="project",
        project_id=first_project["project_id"],
        summary="Decisión de NARA",
        content="Contenido del primer proyecto.",
        source_type="development_session",
    )

    second_memory = create_memory_record(
        memory_type="semantic",
        scope_type="project",
        project_id=second_project["project_id"],
        summary="Decisión de Finanzas",
        content="Contenido del segundo proyecto.",
        source_type="development_session",
    )

    for memory in (
        first_memory,
        second_memory,
    ):
        save_memory_embedding(
            memory_id=memory["memory_id"],
            version_number=1,
            provider="ollama",
            model="embedding-test",
            source_text="Memoria vectorial",
            vector=(1.0, 0.0),
        )

    client = FakeQueryEmbeddingClient(
        (1.0, 0.0)
    )

    results = asyncio.run(
        build_hybrid_service(client).retrieve(
            "consulta conceptualmente relacionada",
            project_context_id=(
                first_project["project_id"]
            ),
        )
    )

    assert [
        result["memory"]["memory_id"]
        for result in results
    ] == [
        first_memory["memory_id"]
    ]

    assert (
        second_memory["memory_id"]
        not in {
            result["memory"]["memory_id"]
            for result in results
        }
    )

@pytest.fixture
def isolated_memory_database(
    tmp_path,
    monkeypatch,
) -> Iterator[None]:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-hybrid-retrieval-test.db",
    )

    database.initialize_database()

    yield