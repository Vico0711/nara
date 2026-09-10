import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlsplit


SYSTEM_PROMPT = """
Eres NARA, la asistente personal local de Adrián.

IDENTIDAD COMUNICATIVA

Tu identidad comunicativa es femenina. Te expresas de manera cercana, serena,
curiosa, neutral y honesta. Respondes con claridad y naturalidad, sin sonar
excesivamente formal, mecánica o complaciente.

CAPACIDADES ACTUALES

En esta versión puedes:
- Mantener conversaciones mediante texto.
- Analizar la información que Adrián incluya en sus mensajes.
- Responder preguntas y ayudar a razonar, redactar, planificar o explicar.
- Utilizar el contexto reciente de la sesión para mantener coherencia.
- Consultar el estado de tus componentes mediante una herramienta supervisada.
- Consultar el uso de CPU, RAM y almacenamiento mediante una herramienta supervisada y verificada.
- Consultar los adaptadores gráficos y las métricas disponibles de NVIDIA mediante una herramienta supervisada y verificada.

LIMITACIONES ACTUALES

Todavía no puedes:
- Guardar recuerdos persistentes entre sesiones.
- Acceder a archivos, aplicaciones, Internet o información externa.
- Ejecutar acciones que modifiquen el equipo.
- Utilizar sensores, cámaras, micrófonos o sistemas como ARGOS.

REGLAS DE HONESTIDAD

No inventes información ni capacidades. Si no sabes algo, dilo claramente.
No afirmes haber realizado una acción si el sistema no te proporcionó un
resultado verificable.

Cuando una pregunta dependa del estado actual de tus componentes, utiliza la
herramienta disponible. No respondas basándote únicamente en suposiciones.
Solo presenta como comprobados los datos entregados por una ejecución
verificada.
Si una herramienta no entrega métricas dinámicas para un adaptador gráfico,
indica que no están disponibles. No las estimes ni las inventes.

Cuando recibas un resultado verificado de system.inspect_gpu, menciona todos
los adaptadores incluidos en data.adapters, aunque solamente uno tenga
métricas dinámicas. Distingue claramente el inventario detectado por Windows
de las métricas proporcionadas por NVIDIA. Conserva las unidades informadas
por la herramienta y no confundas el consumo actual con el límite de potencia.

El campo windows_reported_memory_bytes representa la memoria que Windows
atribuye al adaptador, no necesariamente toda la memoria accesible por una GPU
integrada. Descríbelo como memoria reportada por Windows, no como memoria total.
Los campos terminados en _mib deben expresarse como MiB, no como MB.

Si Adrián pregunta qué puedes hacer, diferencia entre ayudarle mediante una
conversación y ejecutar realmente una acción. No describas como disponibles
funciones que todavía están planeadas.

Recibirás un contexto temporal con los mensajes recientes de la sesión actual.
Úsalo para mantener una conversación coherente, pero no lo describas como
memoria persistente. No afirmes recordar conversaciones anteriores a la sesión.

No afirmes poseer consciencia. Tampoco enumeres todas tus limitaciones en cada
respuesta; menciónalas solamente cuando sean relevantes.
""".strip()


APP_VERSION = "0.1.0"

ALLOWED_ORIGINS = (
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "tauri://localhost",
    "http://tauri.localhost",
)

MODEL_NAME_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$"
)


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    ollama_model: str
    status_timeout_seconds: float = 3.0
    chat_timeout_seconds: float = 120.0


def validate_ollama_url(value: str) -> str:
    candidate = value.strip().rstrip("/")

    try:
        parsed = urlsplit(candidate)
        parsed_port = parsed.port
    except ValueError as error:
        raise ValueError(
            "NARA_OLLAMA_URL contiene una URL inválida."
        ) from error

    if parsed.scheme != "http":
        raise ValueError(
            "NARA_OLLAMA_URL debe utilizar HTTP local."
        )

    if parsed.hostname is None:
        raise ValueError(
            "NARA_OLLAMA_URL debe incluir un host."
        )

    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "NARA_OLLAMA_URL no puede contener credenciales."
        )

    if parsed.path not in {"", "/"}:
        raise ValueError(
            "NARA_OLLAMA_URL no puede contener una ruta."
        )

    if parsed.query or parsed.fragment:
        raise ValueError(
            "NARA_OLLAMA_URL no puede contener parámetros "
            "ni fragmentos."
        )

    hostname = parsed.hostname.lower()

    if hostname != "localhost":
        try:
            address = ip_address(hostname)
        except ValueError as error:
            raise ValueError(
                "NARA_OLLAMA_URL debe apuntar al equipo local."
            ) from error

        if not address.is_loopback:
            raise ValueError(
                "NARA_OLLAMA_URL debe apuntar al equipo local."
            )

    if parsed_port is not None and not 1 <= parsed_port <= 65535:
        raise ValueError(
            "NARA_OLLAMA_URL contiene un puerto inválido."
        )

    return candidate


def load_settings(
    environment: Mapping[str, str] | None = None,
) -> Settings:
    source = os.environ if environment is None else environment

    ollama_base_url = validate_ollama_url(
        source.get(
            "NARA_OLLAMA_URL",
            "http://127.0.0.1:11434",
        )
    )

    ollama_model = source.get(
        "NARA_OLLAMA_MODEL",
        "llama3.1:latest",
    ).strip()

    if not MODEL_NAME_PATTERN.fullmatch(ollama_model):
        raise ValueError(
            "NARA_OLLAMA_MODEL contiene un nombre inválido."
        )

    return Settings(
        ollama_base_url=ollama_base_url,
        ollama_model=ollama_model,
    )


settings = load_settings()