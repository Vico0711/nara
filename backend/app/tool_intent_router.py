import unicodedata
from collections.abc import Sequence

from .schemas import ConversationMessage


SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"
SYSTEM_RESOURCES_TOOL_NAME = "system.inspect_resources"
SYSTEM_GPU_TOOL_NAME = "system.inspect_gpu"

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
    "indica",
    "identifica",
    "como esta",
    "como estan",
)

RESOURCE_TARGET_MARKERS = (
    "cpu",
    "procesador",
    "ram",
    "memoria ram",
    "almacenamiento",
    "espacio en disco",
    "disco principal",
    "recursos del sistema",
    "recursos de tu sistema",
    "recursos de nara",
    "uso del equipo",
)

RESOURCE_MEASUREMENT_MARKERS = (
    "uso",
    "consumo",
    "porcentaje",
    "disponible",
    "capacidad",
    "espacio",
    "recursos",
    "rendimiento",
    "cuanto",
    "cuanta",
)

GPU_TARGET_MARKERS = (
    "gpu",
    "tarjeta grafica",
    "tarjetas graficas",
    "procesador grafico",
    "procesadores graficos",
    "adaptador grafico",
    "adaptadores graficos",
    "rtx",
    "geforce",
    "nvidia",
    "radeon",
    "amd graphics",
)

GPU_MEASUREMENT_MARKERS = (
    "uso",
    "utilizacion",
    "consumo",
    "temperatura",
    "vram",
    "memoria de video",
    "memoria grafica",
    "driver",
    "controlador",
    "modelo",
    "adaptador",
    "instalada",
    "instaladas",
    "estado",
    "rendimiento",
)

GPU_INVENTORY_REQUESTS = (
    "que gpu tengo",
    "cual es mi gpu",
    "cuales son mis gpu",
    "que tarjeta grafica tengo",
    "que tarjetas graficas tengo",
    "que grafica tengo",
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


def requests_system_gpu(message: str) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        GPU_INVENTORY_REQUESTS,
    ):
        return True

    has_target = _contains_any(
        normalized,
        GPU_TARGET_MARKERS,
    )
    has_measurement = _contains_any(
        normalized,
        GPU_MEASUREMENT_MARKERS,
    )
    has_request = _contains_any(
        normalized,
        REQUEST_MARKERS,
    )

    return has_target and has_measurement and has_request


def requests_system_resources(message: str) -> bool:
    normalized = _normalize_text(message)

    has_target = _contains_any(
        normalized,
        RESOURCE_TARGET_MARKERS,
    )
    has_measurement = _contains_any(
        normalized,
        RESOURCE_MEASUREMENT_MARKERS,
    )
    has_request = (
        _contains_any(normalized, REQUEST_MARKERS)
        or "cuanto" in normalized
        or "cuanta" in normalized
    )

    return has_target and has_measurement and has_request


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

    if latest_message.role != "user":
        return ()

    if requests_system_gpu(latest_message.content):
        return (SYSTEM_GPU_TOOL_NAME,)

    if requests_system_resources(latest_message.content):
        return (SYSTEM_RESOURCES_TOOL_NAME,)

    if requests_system_status(latest_message.content):
        return (SYSTEM_STATUS_TOOL_NAME,)

    return ()