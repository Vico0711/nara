import hashlib
import json
import math
import sqlite3
from collections.abc import Collection
from datetime import datetime, timezone

from .. import database
from .models import MemoryEmbeddingRecord


MAX_EMBEDDING_PROVIDER_LENGTH = 40
MAX_EMBEDDING_MODEL_LENGTH = 120
MAX_EMBEDDING_SOURCE_LENGTH = 12000
MAX_EMBEDDING_DIMENSIONS = 8192
MAX_EMBEDDING_BATCH_LOOKUP = 100
MAX_MEMORY_ID_LENGTH = 128


def _normalize_required_text(
    value: object,
    *,
    field_name: str,
    maximum_length: int,
) -> str:
    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} debe ser texto."
        )

    normalized_value = value.strip()

    if not (
        1
        <= len(normalized_value)
        <= maximum_length
    ):
        raise ValueError(
            f"{field_name} debe tener entre 1 y "
            f"{maximum_length} caracteres."
        )

    return normalized_value


def _normalize_version_number(
    version_number: object,
) -> int:
    if (
        isinstance(version_number, bool)
        or not isinstance(version_number, int)
        or version_number < 1
    ):
        raise ValueError(
            "version_number debe ser un entero "
            "mayor o igual a 1."
        )

    return version_number


def _normalize_vector(
    vector: Collection[float],
) -> tuple[float, ...]:
    if isinstance(vector, (str, bytes)):
        raise ValueError(
            "vector debe ser una colección numérica."
        )

    try:
        raw_values = tuple(vector)
    except TypeError as error:
        raise ValueError(
            "vector debe ser una colección numérica."
        ) from error

    if not (
        1
        <= len(raw_values)
        <= MAX_EMBEDDING_DIMENSIONS
    ):
        raise ValueError(
            "El vector debe contener entre 1 y "
            "8192 dimensiones."
        )

    normalized_values: list[float] = []

    for raw_value in raw_values:
        if (
            isinstance(raw_value, bool)
            or not isinstance(
                raw_value,
                (int, float),
            )
        ):
            raise ValueError(
                "El vector contiene valores "
                "no numéricos."
            )

        value = float(raw_value)

        if not math.isfinite(value):
            raise ValueError(
                "El vector contiene valores "
                "no finitos."
            )

        normalized_values.append(value)

    magnitude_squared = sum(
        value * value
        for value in normalized_values
    )

    if magnitude_squared == 0.0:
        raise ValueError(
            "El vector no puede tener magnitud cero."
        )

    return tuple(normalized_values)


def normalize_embedding_source_text(
    source_text: object,
) -> str:
    return _normalize_required_text(
        source_text,
        field_name="source_text",
        maximum_length=MAX_EMBEDDING_SOURCE_LENGTH,
    )


def compute_embedding_content_hash(
    source_text: object,
) -> str:
    normalized_source_text = (
        normalize_embedding_source_text(
            source_text
        )
    )

    return hashlib.sha256(
        normalized_source_text.encode("utf-8")
    ).hexdigest()


def _embedding_row_to_record(
    row: sqlite3.Row,
) -> MemoryEmbeddingRecord:
    try:
        raw_vector = json.loads(
            str(row["vector_json"])
        )
    except (TypeError, ValueError) as error:
        raise RuntimeError(
            "La base de datos contiene un "
            "embedding no válido."
        ) from error

    if not isinstance(raw_vector, list):
        raise RuntimeError(
            "La base de datos contiene un "
            "embedding no válido."
        )

    try:
        vector = _normalize_vector(raw_vector)
    except ValueError as error:
        raise RuntimeError(
            "La base de datos contiene un "
            "embedding no válido."
        ) from error

    dimensions = int(row["dimensions"])

    if len(vector) != dimensions:
        raise RuntimeError(
            "La dimensión almacenada no coincide "
            "con el vector."
        )

    content_hash = str(row["content_hash"])

    if (
        len(content_hash) != 64
        or any(
            character not in "0123456789abcdef"
            for character in content_hash
        )
    ):
        raise RuntimeError(
            "La base de datos contiene un hash "
            "de embedding no válido."
        )

    return {
        "memory_id": str(row["memory_id"]),
        "version_number": int(
            row["version_number"]
        ),
        "provider": str(row["provider"]),
        "model": str(row["model"]),
        "dimensions": dimensions,
        "vector": vector,
        "content_hash": content_hash,
        "created_at": str(row["created_at"]),
    }


def save_memory_embedding(
    *,
    memory_id: str,
    version_number: int,
    provider: str,
    model: str,
    source_text: str,
    vector: Collection[float],
) -> MemoryEmbeddingRecord:
    normalized_memory_id = (
        _normalize_required_text(
            memory_id,
            field_name="memory_id",
            maximum_length=MAX_MEMORY_ID_LENGTH,
        )
    )

    normalized_version_number = (
        _normalize_version_number(
            version_number
        )
    )

    normalized_provider = (
        _normalize_required_text(
            provider,
            field_name="provider",
            maximum_length=(
                MAX_EMBEDDING_PROVIDER_LENGTH
            ),
        )
    )

    normalized_model = _normalize_required_text(
        model,
        field_name="model",
        maximum_length=MAX_EMBEDDING_MODEL_LENGTH,
    )

    normalized_source_text = (
        normalize_embedding_source_text(
            source_text
        )
    )

    normalized_vector = _normalize_vector(vector)

    content_hash = (
        compute_embedding_content_hash(
            normalized_source_text
        )
    )

    vector_json = json.dumps(
        normalized_vector,
        separators=(",", ":"),
        allow_nan=False,
    )

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    with database.database_connection() as connection:
        connection.execute(
            """
            INSERT INTO memory_embeddings (
                memory_id,
                version_number,
                provider,
                model,
                dimensions,
                vector_json,
                content_hash,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (
                memory_id,
                version_number,
                provider,
                model
            )
            DO UPDATE SET
                dimensions = excluded.dimensions,
                vector_json = excluded.vector_json,
                content_hash = excluded.content_hash,
                created_at = excluded.created_at
            """,
            (
                normalized_memory_id,
                normalized_version_number,
                normalized_provider,
                normalized_model,
                len(normalized_vector),
                vector_json,
                content_hash,
                timestamp,
            ),
        )

    embedding = get_memory_embedding(
        memory_id=normalized_memory_id,
        version_number=(
            normalized_version_number
        ),
        provider=normalized_provider,
        model=normalized_model,
    )

    if embedding is None:
        raise RuntimeError(
            "El embedding fue guardado pero no pudo "
            "recuperarse."
        )

    return embedding


def get_memory_embedding(
    *,
    memory_id: str,
    version_number: int,
    provider: str,
    model: str,
) -> MemoryEmbeddingRecord | None:
    normalized_memory_id = (
        _normalize_required_text(
            memory_id,
            field_name="memory_id",
            maximum_length=MAX_MEMORY_ID_LENGTH,
        )
    )

    normalized_version_number = (
        _normalize_version_number(
            version_number
        )
    )

    normalized_provider = (
        _normalize_required_text(
            provider,
            field_name="provider",
            maximum_length=(
                MAX_EMBEDDING_PROVIDER_LENGTH
            ),
        )
    )

    normalized_model = _normalize_required_text(
        model,
        field_name="model",
        maximum_length=MAX_EMBEDDING_MODEL_LENGTH,
    )

    with database.database_connection() as connection:
        row = connection.execute(
            """
            SELECT
                memory_id,
                version_number,
                provider,
                model,
                dimensions,
                vector_json,
                content_hash,
                created_at
            FROM memory_embeddings
            WHERE memory_id = ?
              AND version_number = ?
              AND provider = ?
              AND model = ?
            """,
            (
                normalized_memory_id,
                normalized_version_number,
                normalized_provider,
                normalized_model,
            ),
        ).fetchone()

    if row is None:
        return None

    return _embedding_row_to_record(row)


def get_memory_embeddings_for_versions(
    versions: Collection[tuple[str, int]],
    *,
    provider: str,
    model: str,
) -> dict[
    tuple[str, int],
    MemoryEmbeddingRecord,
]:
    normalized_provider = (
        _normalize_required_text(
            provider,
            field_name="provider",
            maximum_length=(
                MAX_EMBEDDING_PROVIDER_LENGTH
            ),
        )
    )

    normalized_model = _normalize_required_text(
        model,
        field_name="model",
        maximum_length=MAX_EMBEDDING_MODEL_LENGTH,
    )

    if isinstance(versions, (str, bytes)):
        raise ValueError(
            "versions debe ser una colección "
            "de pares."
        )

    try:
        raw_versions = tuple(versions)
    except TypeError as error:
        raise ValueError(
            "versions debe ser una colección "
            "de pares."
        ) from error

    if len(raw_versions) > MAX_EMBEDDING_BATCH_LOOKUP:
        raise ValueError(
            "No pueden consultarse más de "
            "100 versiones a la vez."
        )

    normalized_versions: list[
        tuple[str, int]
    ] = []

    for reference in raw_versions:
        if (
            not isinstance(reference, tuple)
            or len(reference) != 2
        ):
            raise ValueError(
                "Cada referencia debe contener "
                "memory_id y version_number."
            )

        memory_id, version_number = reference

        normalized_reference = (
            _normalize_required_text(
                memory_id,
                field_name="memory_id",
                maximum_length=(
                    MAX_MEMORY_ID_LENGTH
                ),
            ),
            _normalize_version_number(
                version_number
            ),
        )

        if (
            normalized_reference
            not in normalized_versions
        ):
            normalized_versions.append(
                normalized_reference
            )

    if not normalized_versions:
        return {}

    reference_clauses = " OR ".join(
        "(memory_id = ? AND version_number = ?)"
        for _ in normalized_versions
    )

    parameters: list[object] = [
        normalized_provider,
        normalized_model,
    ]

    for memory_id, version_number in (
        normalized_versions
    ):
        parameters.extend(
            (
                memory_id,
                version_number,
            )
        )

    with database.database_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT
                memory_id,
                version_number,
                provider,
                model,
                dimensions,
                vector_json,
                content_hash,
                created_at
            FROM memory_embeddings
            WHERE provider = ?
              AND model = ?
              AND (
                  {reference_clauses}
              )
            """,
            parameters,
        ).fetchall()

    records = [
        _embedding_row_to_record(row)
        for row in rows
    ]

    return {
        (
            record["memory_id"],
            record["version_number"],
        ): record
        for record in records
    }