import re

from .store import MAX_MEMORY_CONTENT_LENGTH


_REQUEST_PREFIX = (
    r"^\s*¿?\s*"
    r"(?:nara\s*[,;:]?\s*)?"
    r"(?:(?:por cierto|además|ademas|"
    r"una cosa más|una cosa mas|otra cosa|"
    r"por ahora no)\s*[,;:]\s*)?"
    r"(?:por favor\s+)?"
)

MEMORY_REMEMBER_REQUEST_PATTERNS = (
    re.compile(
        (
            _REQUEST_PREFIX
            + r"(?:(?:puedes|podrias|podrías)\s+)?"
            r"(?:recuerda|recordar)\s+que\s+"
            r"(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        (
            _REQUEST_PREFIX
            + r"no\s+olvides\s+que\s+"
            r"(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        (
            _REQUEST_PREFIX
            + r"guarda(?:\s+esto)?\s+en\s+tu\s+"
            r"memoria(?:\s+que)?\s*[:,]?\s*"
            r"(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
)

_ADDITIONAL_OPERATION_PATTERN = re.compile(
    (
        r"(?:[.;]\s*|\s+y\s+)"
        r"(?:por favor\s+)?"
        r"(?:mu[eé]strame|lista|consulta|abre|"
        r"enfoca|busca|crea|registra|entra|ponte)"
        r"\b"
    ),
    re.IGNORECASE,
)


def _normalize_requested_content(
    message: str,
    content: str,
) -> str | None:
    normalized = content.strip()

    if (
        message.lstrip().startswith("¿")
        and normalized.endswith("?")
    ):
        normalized = normalized[:-1].rstrip()

    if not normalized:
        return None

    if not re.search(r"\w", normalized, re.UNICODE):
        return None

    if len(normalized) > MAX_MEMORY_CONTENT_LENGTH:
        return None

    if _ADDITIONAL_OPERATION_PATTERN.search(
        normalized
    ):
        return None

    return normalized


def requested_memory_content(
    message: str,
) -> str | None:
    if not isinstance(message, str):
        return None

    for pattern in MEMORY_REMEMBER_REQUEST_PATTERNS:
        match = pattern.match(message)

        if match is None:
            continue

        return _normalize_requested_content(
            message,
            match.group("content"),
        )

    return None


def has_memory_remember_intent(
    message: str,
) -> bool:
    return requested_memory_content(message) is not None