import asyncio
import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from app import database
from app.memory.ollama_embeddings import (
    OllamaEmbeddingClient,
    OllamaEmbeddingError,
    OllamaEmbeddingTimeoutError,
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
        tmp_path / "nara-embedding-client-test.db",
    )

    database.initialize_database()

    yield


def test_generates_embedding_batch(
    isolated_memory_database,
) -> None:
    captured_payload: dict[str, Any] = {}

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        assert request.url.path == "/api/embed"

        captured_payload.update(
            json.loads(request.content)
        )

        return httpx.Response(
            200,
            json={
                "model": "qwen3-embedding:0.6b",
                "embeddings": [
                    [0.1, 0.2, 0.3],
                    [0.4, 0.5, 0.6],
                ],
                "total_duration": 2_400_000,
            },
        )

    client = OllamaEmbeddingClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3-embedding:0.6b",
        timeout_seconds=5.0,
        transport=httpx.MockTransport(handler),
    )

    batch = asyncio.run(
        client.embed_texts(
            (
                "Primer texto",
                "Segundo texto",
            )
        )
    )

    assert captured_payload == {
        "model": "qwen3-embedding:0.6b",
        "input": [
            "Primer texto",
            "Segundo texto",
        ],
        "truncate": False,
        "keep_alive": "30s",
    }

    assert batch.model == (
        "qwen3-embedding:0.6b"
    )
    assert batch.vectors == (
        (0.1, 0.2, 0.3),
        (0.4, 0.5, 0.6),
    )
    assert batch.dimensions == 3
    assert batch.duration_ms == 2


def test_generates_single_embedding() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "embedding-test",
                "embeddings": [
                    [0.25, -0.5],
                ],
            },
        )

    client = OllamaEmbeddingClient(
        model="embedding-test",
        transport=httpx.MockTransport(handler),
    )

    vector = asyncio.run(
        client.embed_text("Texto de prueba")
    )

    assert vector == (0.25, -0.5)


def test_reports_embedding_timeout() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        raise httpx.ReadTimeout(
            "forced timeout",
            request=request,
        )

    client = OllamaEmbeddingClient(
        model="embedding-test",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(
        OllamaEmbeddingTimeoutError
    ):
        asyncio.run(
            client.embed_text("Texto")
        )


def test_reports_embedding_http_error() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            404,
            json={
                "error": "model not found",
            },
        )

    client = OllamaEmbeddingClient(
        model="embedding-test",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(OllamaEmbeddingError):
        asyncio.run(
            client.embed_text("Texto")
        )


def test_rejects_non_json_embedding_response() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"not-json",
        )

    client = OllamaEmbeddingClient(
        model="embedding-test",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(OllamaEmbeddingError):
        asyncio.run(
            client.embed_text("Texto")
        )


@pytest.mark.parametrize(
    "payload",
    (
        [],
        {},
        {
            "model": "embedding-test",
            "embeddings": "invalid",
        },
        {
            "model": "embedding-test",
            "embeddings": [],
        },
        {
            "model": "embedding-test",
            "embeddings": [
                [0.1, 0.2],
                [0.3],
            ],
        },
        {
            "model": "embedding-test",
            "embeddings": [
                [0.1, True],
                [0.2, 0.3],
            ],
        },
        {
            "model": 123,
            "embeddings": [
                [0.1, 0.2],
                [0.3, 0.4],
            ],
        },
    ),
)
def test_rejects_invalid_embedding_response(
    payload: Any,
) -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            json=payload,
        )

    client = OllamaEmbeddingClient(
        model="embedding-test",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(OllamaEmbeddingError):
        asyncio.run(
            client.embed_texts(
                (
                    "Primer texto",
                    "Segundo texto",
                )
            )
        )


@pytest.mark.parametrize(
    "texts",
    (
        (),
        "Texto directo",
        (" ",),
        (123,),
        tuple(
            "texto"
            for _ in range(65)
        ),
    ),
)
def test_validates_embedding_inputs(
    texts: Any,
) -> None:
    client = OllamaEmbeddingClient(
        model="embedding-test",
    )

    with pytest.raises(ValueError):
        asyncio.run(
            client.embed_texts(texts)
        )