import unicodedata
from collections.abc import Sequence

from .schemas import ConversationMessage


SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"

SYSTEM_TARGET_MARKERS = (
    "tu estado",
    "estado de nara",
    "tus componentes",
    "componentes de nara",
    "tu sistema",
    "sistema de nara",
    "nucleo",
    "ollama",
    "sqlite",
    "base de datos",
    "servicios de nara",
)

STATUS_MARKERS = (
    "estado",
    "diagnostico",
    "componente",
    "funcionando",
    "funciona correctamente",
    "conectado",
    "conexion",
    "disponible",
    "salud",
    "como esta",
    "como estan",
)

REQUEST_MARKERS = (
    "consulta",
    "consultar",
    "comprueba",
    "comprobar",
    "verifica",
    "verificar",
    "revisa",
    "revisar",
    "ejecuta",
    "dime",
    "muestra",
    "como esta",
    "como estan",
)


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize(
        "NFKD",
        value.casefold(),
    )

    without_accents = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )

    return " ".join(without_accents.split())


def _contains_any(
    text: str,
    markers: tuple[str, ...],
) -> bool:
    return any(marker in text for marker in markers)


def requests_system_status(message: str) -> bool:
    normalized = _normalize_text(message)

    has_target = _contains_any(
        normalized,
        SYSTEM_TARGET_MARKERS,
    )
    has_status_context = _contains_any(
        normalized,
        STATUS_MARKERS,
    )
    has_request = _contains_any(
        normalized,
        REQUEST_MARKERS,
    )

    return has_target and has_status_context and has_request


def select_tool_names(
    messages: Sequence[ConversationMessage],
) -> tuple[str, ...]:
    if not messages:
        return ()

    latest_message = messages[-1]

    if (
        latest_message.role == "user"
        and requests_system_status(latest_message.content)
    ):
        return (SYSTEM_STATUS_TOOL_NAME,)

    return ()