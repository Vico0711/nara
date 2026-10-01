import pytest

from app.config import load_settings, validate_ollama_url


def test_loads_safe_default_settings() -> None:
    settings = load_settings({})

    assert settings.ollama_base_url == "http://127.0.0.1:11434"
    assert settings.ollama_model == "llama3.1:latest"
    assert settings.ollama_embedding_model == (
        "qwen3-embedding:0.6b"
    )
    assert settings.embedding_timeout_seconds == 30.0


def test_accepts_only_loopback_addresses() -> None:
    valid_urls = (
        "http://localhost:11434",
        "http://127.0.0.1:11434",
        "http://[::1]:11434",
    )

    for url in valid_urls:
        assert validate_ollama_url(url) == url


def test_rejects_unsafe_ollama_urls() -> None:
    unsafe_urls = (
        "https://example.com",
        "http://192.168.1.20:11434",
        "http://user:secret@127.0.0.1:11434",
        "http://127.0.0.1:11434/private",
    )

    for url in unsafe_urls:
        with pytest.raises(ValueError):
            validate_ollama_url(url)


def test_rejects_invalid_model_name() -> None:
    with pytest.raises(ValueError):
        load_settings(
            {
                "NARA_OLLAMA_MODEL": "../../modelo inválido",
            }
        )

def test_accepts_custom_embedding_model() -> None:
    settings = load_settings(
        {
            "NARA_OLLAMA_EMBEDDING_MODEL": (
                "embeddinggemma:latest"
            ),
        }
    )

    assert settings.ollama_embedding_model == (
        "embeddinggemma:latest"
    )


def test_rejects_invalid_embedding_model_name() -> None:
    with pytest.raises(ValueError):
        load_settings(
            {
                "NARA_OLLAMA_EMBEDDING_MODEL": (
                    "../../modelo inválido"
                ),
            }
        )