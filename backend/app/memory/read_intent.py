import re
import unicodedata


MEMORY_IDENTIFIER_PATTERN = re.compile(
    (
        r"\b"
        r"[0-9a-f]{8}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{12}"
        r"\b"
    ),
    re.IGNORECASE,
)

MEMORY_READ_GUIDANCE_PATTERNS = (
    re.compile(
        (
            r"\b(?:explicame|indicame)\s+como\b"
            r".{0,80}"
            r"\b(?:listar|consultar|ver|mostrar|"
            r"inspeccionar)\b"
            r".{0,60}"
            r"\b(?:memorias?|recuerdos?)\b"
        )
    ),
    re.compile(
        (
            r"\bcomo\s+(?:puedo|podria|se\s+puede)\b"
            r".{0,80}"
            r"\b(?:listar|consultar|ver|mostrar|"
            r"inspeccionar)\b"
            r".{0,60}"
            r"\b(?:memorias?|recuerdos?)\b"
        )
    ),
)

MEMORY_READ_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\b(?:no|nunca)\s+(?:me\s+)?"
            r"(?:muestres|listes|consultes|revises|"
            r"inspecciones|abras|leas)\b"
            r".{0,80}"
            r"\b(?:memorias?|recuerdos?)\b"
        )
    ),
    re.compile(
        (
            r"\bno\s+(?:quiero|deseo)\b"
            r".{0,80}"
            r"\b(?:ver|listar|consultar|mostrar|"
            r"revisar|inspeccionar)\b"
            r".{0,60}"
            r"\b(?:memorias?|recuerdos?)\b"
        )
    ),
)

MEMORY_MUTATION_PATTERNS = (
    re.compile(
        (
            r"\b(?:elimina|eliminar|borra|borrar|"
            r"corrige|corregir|actualiza|actualizar|"
            r"cambia|cambiar|desactiva|desactivar)\b"
            r".{0,100}"
            r"\b(?:memoria|recuerdo)\b"
        )
    ),
)

MEMORY_LIST_REQUEST_PATTERNS = (
    re.compile(
        (
            r"\b(?:muestrame|muestra|listame|lista|"
            r"enumera|consulta|revisa|dime|ensename)\b"
            r".{0,80}"
            r"\b(?:(?:mis|las|tus)\s+)?"
            r"(?:memorias|recuerdos)\b"
        )
    ),
    re.compile(
        (
            r"\b(?:que|cuales)\s+"
            r"(?:memorias|recuerdos)\b"
            r".{0,80}"
            r"\b(?:tienes|guardas|recuerdas|conservas)\b"
        )
    ),
    re.compile(
        (
            r"\b(?:que|cuales)\s+(?:son\s+)?"
            r"(?:mis|las|tus)\s+"
            r"(?:memorias|recuerdos)\b"
        )
    ),
    re.compile(
        (
            r"\bque\s+recuerdas\b"
            r".{0,40}"
            r"\b(?:de|sobre)\s+mi\b"
        )
    ),
    re.compile(
        (
            r"\b(?:muestrame|dime|ensename|revisa)\b"
            r".{0,40}"
            r"\blo\s+que\s+recuerdas\b"
            r".{0,40}"
            r"\b(?:de|sobre)\s+mi\b"
        )
    ),
)

MEMORY_INSPECT_REQUEST_PATTERNS = (
    re.compile(
        (
            r"\b(?:muestrame|muestra|consulta|revisa|"
            r"inspecciona|abre|lee|dame)\b"
            r".{0,120}"
            r"\b(?:memoria|recuerdo)\b"
        )
    ),
    re.compile(
        (
            r"\bque\s+(?:contiene|dice|guarda)\b"
            r".{0,60}"
            r"\b(?:memoria|recuerdo)\b"
        )
    ),
)

MEMORY_LIMIT_PATTERNS = (
    re.compile(
        (
            r"\b(?:ultimas|primeras)\s+"
            r"(?P<limit>\d{1,3})\s+"
            r"(?:memorias|recuerdos)\b"
        )
    ),
    re.compile(
        (
            r"\b(?:muestrame|lista)\s+"
            r"(?P<limit>\d{1,3})\s+"
            r"(?:memorias|recuerdos)\b"
        )
    ),
)

MEMORY_TYPE_MARKERS = {
    "semantic": (
        "memoria semantica",
        "memorias semanticas",
        "recuerdo semantico",
        "recuerdos semanticos",
        "semantica",
        "semanticas",
        "semantico",
        "semanticos",
    ),
    "episodic": (
        "memoria episodica",
        "memorias episodicas",
        "recuerdo episodico",
        "recuerdos episodicos",
        "episodica",
        "episodicas",
        "episodico",
        "episodicos",
    ),
    "procedural": (
        "memoria procedimental",
        "memorias procedimentales",
        "recuerdo procedimental",
        "recuerdos procedimentales",
        "procedimental",
        "procedimentales",
    ),
}


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize(
        "NFKD",
        value,
    )
    without_accents = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )

    return " ".join(
        without_accents.lower().split()
    )


def _matches_any(
    value: str,
    patterns: tuple[re.Pattern[str], ...],
) -> bool:
    return any(
        pattern.search(value) is not None
        for pattern in patterns
    )


def requested_memory_id(
    message: str,
) -> str | None:
    match = MEMORY_IDENTIFIER_PATTERN.search(message)

    if match is None:
        return None

    return match.group(0).lower()


def has_memory_list_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if requested_memory_id(message) is not None:
        return False

    if _matches_any(
        normalized,
        MEMORY_READ_GUIDANCE_PATTERNS,
    ):
        return False

    if _matches_any(
        normalized,
        MEMORY_READ_NEGATION_PATTERNS,
    ):
        return False

    return _matches_any(
        normalized,
        MEMORY_LIST_REQUEST_PATTERNS,
    )


def has_memory_inspect_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if requested_memory_id(message) is None:
        return False

    if _matches_any(
        normalized,
        MEMORY_READ_GUIDANCE_PATTERNS,
    ):
        return False

    if _matches_any(
        normalized,
        MEMORY_READ_NEGATION_PATTERNS,
    ):
        return False

    if _matches_any(
        normalized,
        MEMORY_MUTATION_PATTERNS,
    ):
        return False

    return _matches_any(
        normalized,
        MEMORY_INSPECT_REQUEST_PATTERNS,
    )


def requested_memory_list_arguments(
    message: str,
) -> dict[str, object] | None:
    if not has_memory_list_intent(message):
        return None

    normalized = _normalize_text(message)
    arguments: dict[str, object] = {}

    for pattern in MEMORY_LIMIT_PATTERNS:
        match = pattern.search(normalized)

        if match is None:
            continue

        limit = int(match.group("limit"))

        if not 1 <= limit <= 50:
            return None

        arguments["limit"] = limit
        break

    selected_types = [
        memory_type
        for memory_type, markers
        in MEMORY_TYPE_MARKERS.items()
        if any(
            marker in normalized
            for marker in markers
        )
    ]

    if len(selected_types) > 1:
        return None

    if selected_types:
        arguments["memory_type"] = selected_types[0]

    return arguments


def requested_memory_inspect_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_memory_inspect_intent(message):
        return None

    memory_id = requested_memory_id(message)

    if memory_id is None:
        return None

    return {
        "memory_id": memory_id,
    }