import re
import unicodedata
import math
from collections.abc import Collection

from .context import (
    list_contextual_memory_records,
)
from .embedding_store import (
    get_memory_embeddings_for_versions,
)
from .models import (
    MemoryRecord,
    MemoryRetrievalResult,
    MemoryType,
)
from .ollama_embeddings import (
    OllamaEmbeddingError,
    ollama_embedding_client,
)


MAX_MEMORY_QUERY_LENGTH = 500
MAX_MEMORY_RETRIEVAL_LIMIT = 20
MEMORY_RETRIEVAL_CANDIDATE_LIMIT = 100

RETRIEVABLE_MEMORY_TYPES = frozenset(
    {
        "semantic",
        "episodic",
    }
)

_WORD_PATTERN = re.compile(r"[a-z0-9]+")

_STOP_WORDS = frozenset(
    {
        "a",
        "al",
        "algo",
        "como",
        "con",
        "cual",
        "cuando",
        "de",
        "del",
        "el",
        "ella",
        "en",
        "es",
        "esta",
        "este",
        "esto",
        "la",
        "las",
        "lo",
        "los",
        "me",
        "mi",
        "mis",
        "para",
        "por",
        "que",
        "se",
        "sobre",
        "su",
        "sus",
        "un",
        "una",
        "y",
        "yo",
    }
)


def _normalize_text(
    value: str,
) -> str:
    decomposed = unicodedata.normalize(
        "NFKD",
        value.casefold(),
    )

    without_accents = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )

    return " ".join(
        _WORD_PATTERN.findall(without_accents)
    )


def _tokenize_query(
    query: str,
) -> tuple[str, ...]:
    normalized_query = _normalize_text(query)

    tokens = tuple(
        dict.fromkeys(
            token
            for token in normalized_query.split()
            if (
                len(token) >= 2
                and token not in _STOP_WORDS
            )
        )
    )

    if not tokens:
        raise ValueError(
            "La consulta no contiene términos "
            "útiles para buscar."
        )

    return tokens


def _tokens_match(
    query_token: str,
    field_token: str,
) -> bool:
    if query_token == field_token:
        return True

    if (
        len(query_token) < 5
        or len(field_token) < 5
    ):
        return False

    return (
        query_token.startswith(field_token)
        or field_token.startswith(query_token)
    )


def _score_field(
    query_tokens: tuple[str, ...],
    field_value: str | None,
    *,
    exact_weight: float,
    partial_weight: float,
) -> tuple[float, set[str]]:
    if not field_value:
        return 0.0, set()

    field_tokens = tuple(
        _normalize_text(field_value).split()
    )

    score = 0.0
    matched_terms: set[str] = set()

    for query_token in query_tokens:
        if query_token in field_tokens:
            score += exact_weight
            matched_terms.add(query_token)
            continue

        if any(
            _tokens_match(
                query_token,
                field_token,
            )
            for field_token in field_tokens
        ):
            score += partial_weight
            matched_terms.add(query_token)

    return score, matched_terms


def _score_memory(
    *,
    normalized_query: str,
    query_tokens: tuple[str, ...],
    memory: MemoryRecord,
) -> MemoryRetrievalResult | None:
    summary_score, summary_terms = _score_field(
        query_tokens,
        memory["summary"],
        exact_weight=4.0,
        partial_weight=2.0,
    )

    topic_score, topic_terms = _score_field(
        query_tokens,
        memory["topic"],
        exact_weight=3.0,
        partial_weight=1.5,
    )

    content_score, content_terms = _score_field(
        query_tokens,
        memory["content"],
        exact_weight=1.5,
        partial_weight=0.75,
    )

    matched_terms = (
        summary_terms
        | topic_terms
        | content_terms
    )

    if not matched_terms:
        return None

    base_score = (
        summary_score
        + topic_score
        + content_score
    )

    normalized_summary = _normalize_text(
        memory["summary"]
    )

    normalized_topic = _normalize_text(
        memory["topic"] or ""
    )

    normalized_content = _normalize_text(
        memory["content"]
    )

    if normalized_query in normalized_summary:
        base_score += 6.0

    if (
        normalized_topic
        and normalized_query in normalized_topic
    ):
        base_score += 4.0

    if normalized_query in normalized_content:
        base_score += 2.0

    confidence_multiplier = (
        0.5
        + (
            float(memory["confidence"])
            * 0.5
        )
    )

    relevance_score = round(
        base_score * confidence_multiplier,
        6,
    )

    return {
        "memory": memory,
        "relevance_score": relevance_score,
        "matched_terms": sorted(matched_terms),
        "retrieval_method": "lexical",
        "vector_similarity": None,
    }


def _normalize_memory_types(
    memory_types: Collection[str],
) -> tuple[MemoryType, ...]:
    if isinstance(memory_types, str):
        raise ValueError(
            "memory_types debe ser una colección "
            "de tipos de memoria."
        )

    normalized_types: list[MemoryType] = []

    for memory_type in memory_types:
        if not isinstance(memory_type, str):
            raise ValueError(
                "Cada tipo de memoria debe ser texto."
            )

        normalized_type = (
            memory_type.strip().lower()
        )

        if (
            normalized_type
            not in RETRIEVABLE_MEMORY_TYPES
        ):
            raise ValueError(
                "La recuperación admite únicamente "
                "memorias semantic y episodic."
            )

        if normalized_type not in normalized_types:
            normalized_types.append(
                normalized_type  # type: ignore[arg-type]
            )

    if not normalized_types:
        raise ValueError(
            "Debe seleccionarse al menos un tipo "
            "de memoria."
        )

    return tuple(normalized_types)


def retrieve_relevant_memories(
    query: str,
    *,
    project_context_id: str | None = None,
    memory_types: Collection[str] = (
        "semantic",
        "episodic",
    ),
    minimum_confidence: float = 0.0,
    limit: int = 5,
) -> list[MemoryRetrievalResult]:
    if not isinstance(query, str):
        raise ValueError(
            "query debe ser texto."
        )

    normalized_query = _normalize_text(query)

    if not (
        1
        <= len(normalized_query)
        <= MAX_MEMORY_QUERY_LENGTH
    ):
        raise ValueError(
            "query debe tener entre 1 y "
            "500 caracteres."
        )

    query_tokens = _tokenize_query(query)

    normalized_memory_types = (
        _normalize_memory_types(memory_types)
    )

    if (
        isinstance(minimum_confidence, bool)
        or not isinstance(
            minimum_confidence,
            (int, float),
        )
    ):
        raise ValueError(
            "minimum_confidence debe ser un número "
            "entre 0 y 1."
        )

    normalized_minimum_confidence = float(
        minimum_confidence
    )

    if not (
        0.0
        <= normalized_minimum_confidence
        <= 1.0
    ):
        raise ValueError(
            "minimum_confidence debe ser un número "
            "entre 0 y 1."
        )

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_MEMORY_RETRIEVAL_LIMIT
    ):
        raise ValueError(
            "limit debe ser un entero entre 1 y 20."
        )

    candidates_by_id: dict[
        str,
        MemoryRecord,
    ] = {}

    for memory_type in normalized_memory_types:
        candidates = list_contextual_memory_records(
            project_context_id=(
                project_context_id
            ),
            memory_type=memory_type,
            active_only=True,
            include_expired=False,
            limit=(
                MEMORY_RETRIEVAL_CANDIDATE_LIMIT
            ),
        )

        for memory in candidates:
            if (
                float(memory["confidence"])
                < normalized_minimum_confidence
            ):
                continue

            candidates_by_id[
                memory["memory_id"]
            ] = memory

    results: list[MemoryRetrievalResult] = []

    for memory in candidates_by_id.values():
        scored_memory = _score_memory(
            normalized_query=normalized_query,
            query_tokens=query_tokens,
            memory=memory,
        )

        if scored_memory is not None:
            results.append(scored_memory)

    # Los ordenamientos estables producen:
    # relevance_score DESC,
    # updated_at DESC,
    # memory_id ASC.
    results.sort(
        key=lambda result: (
            result["memory"]["memory_id"]
        )
    )

    results.sort(
        key=lambda result: (
            result["memory"]["updated_at"]
        ),
        reverse=True,
    )

    results.sort(
        key=lambda result: (
            result["relevance_score"]
        ),
        reverse=True,
    )

    return results[:limit]