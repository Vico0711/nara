import unicodedata
import re

from pathlib import PurePosixPath

from collections.abc import Sequence

from .schemas import ConversationMessage

from .tools.file_paths import (
    normalize_relative_path,
)

from .tools.file_read_text_policy import (
    ALLOWED_TEXT_EXTENSIONS,
)

from .memory.remember_intent import (
    has_memory_remember_intent,
)

from .memory.read_intent import (
    has_memory_inspect_intent,
    has_memory_list_intent,
    requested_memory_id,
    requested_memory_inspect_arguments,
    requested_memory_list_arguments,
)

SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"
SYSTEM_RESOURCES_TOOL_NAME = "system.inspect_resources"
SYSTEM_GPU_TOOL_NAME = "system.inspect_gpu"
SYSTEM_PROCESSES_TOOL_NAME = "system.inspect_processes"
SYSTEM_RECENT_ERRORS_TOOL_NAME = (
    "system.inspect_recent_errors"
)
SYSTEM_DIAGNOSTICS_TOOL_NAME = (
    "system.inspect_diagnostics"
)
APPLICATION_STATUS_TOOL_NAME = (
    "applications.inspect_status"
)
APPLICATION_OPEN_TOOL_NAME = "applications.open"

APPLICATION_FOCUS_TOOL_NAME = (
    "applications.focus"
)

FILE_LIST_DIRECTORY_TOOL_NAME = (
    "files.list_directory"
)

FILE_SEARCH_TOOL_NAME = "files.search"

FILE_METADATA_TOOL_NAME = (
    "files.inspect_metadata"
)

FILE_READ_TEXT_TOOL_NAME = "files.read_text"

PROJECT_REGISTER_TOOL_NAME = (
    "projects.register"
)

PROJECT_LIST_TOOL_NAME = "projects.list"

NOTE_CREATE_TOOL_NAME = "notes.create"
NOTE_LIST_TOOL_NAME = "notes.list"
NOTE_GET_TOOL_NAME = "notes.get"
MEMORY_LIST_TOOL_NAME = "memory.list"
MEMORY_INSPECT_TOOL_NAME = "memory.inspect"
MEMORY_REMEMBER_TOOL_NAME = "memory.remember"

LIFECYCLE_REST_ACTION_MARKERS = (
    "entra en reposo",
    "entres en reposo",
    "ponte en reposo",
    "ve a reposo",
    "activa el modo reposo",
    "inicia el modo reposo",
    "vete a descansar",
    "puedes descansar",
    "podrias descansar",
    "descansa",
    "tomate un breake",
)

LIFECYCLE_REST_GUIDANCE_MARKERS = (
    "como entrar en reposo",
    "como funciona el modo reposo",
    "que significa entrar en reposo",
    "explicame el modo reposo",
    "explicame como entrar en reposo",
    "que pasa si entras en reposo",
)

LIFECYCLE_REST_NEGATION_MARKERS = (
    "no entres en reposo",
    "no te pongas en reposo",
    "no vayas a reposo",
    "no actives el modo reposo",
    "no inicies el modo reposo",
    "no descanses",
    "todavia no",
    "aun no",
)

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
    "estado del sistema",
    "estado actual del sistema",
    "estado general del sistema",
    "autoanalisis",
    "autodiagnostico",
    "tu funcionamiento",
    "todo este funcionando",
    "todo funciona",
    "todo en orden",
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
    "autoanalisis",
    "autodiagnostico",
    "revision",
    "en orden",
    "problema",
    "error",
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
    "digas",
    "decirme",
    "quiero saber",
    "quisiera saber",
    "me gustaria saber",
    "me gustaria conocer",
    "reporta",
    "reportame",
    "realiza",
    "realizar",
    "haz",
    "puedes decirme",
    "podrias decirme",
    "dame",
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
    "actual",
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

RECENT_ERROR_TARGET_MARKERS = (
    "errores internos de nara",
    "fallos internos de nara",
    "errores internos",
    "fallos internos",
    "errores recientes",
    "fallos recientes",
    "registro de errores",
    "registro de fallos",
    "auditoria de errores",
    "auditoria de fallos",
    "eventos fallidos",
)

RECENT_ERROR_QUERY_MARKERS = (
    "hay",
    "existen",
    "registraste",
    "registrados",
    "registradas",
    "ocurrieron",
    "has tenido",
)

PROCESS_TARGET_MARKERS = (
    "procesos de nara",
    "procesos relacionados con nara",
    "procesos relevantes de nara",
    "proceso de nara",
    "proceso del nucleo",
    "proceso de ollama",
    "proceso del supervisor",
    "servicios de nara",
    "supervisor independiente",
    "watchdog",
    "uvicorn",
)

PROCESS_STATE_MARKERS = (
    "proceso",
    "procesos",
    "ejecutandose",
    "en ejecucion",
    "corriendo",
    "activo",
    "activos",
    "instancia",
    "instancias",
    "pid",
    "estado",
)

APPLICATION_TARGET_MARKERS = (
    "aplicaciones autorizadas",
    "aplicacion autorizada",
    "programas autorizados",
    "programa autorizado",
    "aplicaciones permitidas",
    "programas permitidos",
    "visual studio code",
    "vscode",
    "explorador de archivos",
    "bloc de notas",
    "notepad",
    "calculadora",
    "terminal de windows",
    "windows terminal",
    "opera",
)

APPLICATION_STATE_MARKERS = (
    "estado",
    "abierta",
    "abiertas",
    "abierto",
    "abiertos",
    "en ejecucion",
    "ejecutandose",
    "corriendo",
    "activa",
    "activas",
    "activo",
    "activos",
)

APPLICATION_QUERY_MARKERS = (
    "esta ",
    "estan ",
    "cuales estan",
    "que aplicaciones",
    "que programas",
)

APPLICATION_ALIASES = {
    "visual_studio_code": (
        "visual studio code",
        "vs code",
        "vscode",
    ),
    "file_explorer": (
        "explorador de archivos",
        "explorador",
    ),
    "notepad": (
        "bloc de notas",
        "notepad",
    ),
    "calculator": (
        "calculadora",
    ),
    "windows_terminal": (
        "terminal de windows",
        "windows terminal",
    ),
    "opera_browser": (
        "navegador opera",
        "opera",
    ),
}

APPLICATION_OPEN_ACTION_MARKERS = (
    "abre",
    "abras",
    "abrir",
    "inicia",
    "iniciar",
    "ejecuta",
    "ejecutar",
    "lanza",
    "lanzar",
)

APPLICATION_OPEN_GUIDANCE_MARKERS = (
    "como abrir",
    "como puedo abrir",
    "como se abre",
    "explicame como abrir",
    "instrucciones para abrir",
)

APPLICATION_FOCUS_DIRECT_ACTION_MARKERS = (
    "enfoca",
    "enfocar",
    "activa la ventana",
    "activar la ventana",
)

APPLICATION_FOCUS_POSITION_ACTION_MARKERS = (
    "pon",
    "poner",
    "trae",
    "traer",
)

APPLICATION_FOCUS_POSITION_MARKERS = (
    "en primer plano",
    "al frente",
)

APPLICATION_FOCUS_GUIDANCE_MARKERS = (
    "como enfocar",
    "como puedo enfocar",
    "como poner en primer plano",
    "como traer al frente",
    "explicame como enfocar",
    "instrucciones para enfocar",
)

DESKTOP_ROOT_MARKERS = (
    "mi escritorio",
    "el escritorio",
    "del escritorio",
    "en el escritorio",
)

FILE_SEARCH_ACTION_MARKERS = (
    "busca",
    "buscar",
    "buscame",
    "encuentra",
    "encontrar",
    "encuentrame",
    "localiza",
    "localizar",
    "localizame",
)


FILE_SEARCH_OBJECT_MARKERS = (
    "archivo",
    "archivos",
    "documento",
    "documentos",
    "carpeta",
    "carpetas",
)


FILE_SEARCH_GUIDANCE_MARKERS = (
    "como buscar",
    "como puedo buscar",
    "como encontrar",
    "como puedo encontrar",
    "explicame como buscar",
    "instrucciones para buscar",
)


MAX_FILE_SEARCH_QUERY_LENGTH = 128


FILE_SEARCH_ACTION_PATTERN = re.compile(
    (
        r"\b(?:"
        r"búscame|buscame|busca|buscar|"
        r"encuéntrame|encuentrame|encuentra|encontrar|"
        r"localízame|localizame|localiza|localizar"
        r")\b"
    ),
    re.IGNORECASE,
)


FILE_SEARCH_DESKTOP_SUFFIX_PATTERN = re.compile(
    (
        r",?\s+(?:"
        r"en|dentro\s+de|del|de"
        r")\s+(?:mi\s+|el\s+)?escritorio$"
    ),
    re.IGNORECASE,
)


FILE_SEARCH_DETERMINER_PATTERN = re.compile(
    (
        r"^(?:"
        r"un|una|el|la|los|las|mi|mis"
        r")(?:\s+|$)"
    ),
    re.IGNORECASE,
)


FILE_SEARCH_OBJECT_PATTERN = re.compile(
    (
        r"^(?:"
        r"archivo|archivos|"
        r"documento|documentos|"
        r"carpeta|carpetas"
        r")(?:\s+|$)"
    ),
    re.IGNORECASE,
)


FILE_SEARCH_NAMING_PATTERN = re.compile(
    (
        r"^(?:"
        r"llamado|llamada|llamados|llamadas|"
        r"nombrado|nombrada|nombrados|nombradas|"
        r"con\s+el\s+nombre\s+de|"
        r"que\s+se\s+llame"
        r")(?:\s+|$)"
    ),
    re.IGNORECASE,
)

FILE_METADATA_CONTEXT_MARKERS = (
    "metadatos",
    "informacion del archivo",
    "informacion de la carpeta",
    "detalles del archivo",
    "detalles de la carpeta",
    "cuanto pesa",
    "tamano de",
    "peso de",
    "cuando fue modificado",
    "cuando fue modificada",
    "fecha de modificacion",
    "ultima modificacion",
)


FILE_METADATA_DIRECT_QUESTION_MARKERS = (
    "cuanto pesa",
    "cuando fue modificado",
    "cuando fue modificada",
    "fecha de modificacion",
    "ultima modificacion",
)


FILE_METADATA_GUIDANCE_MARKERS = (
    "que son los metadatos",
    "como ver los metadatos",
    "como consultar los metadatos",
    "explicame los metadatos",
    "que significa metadatos",
)


FILE_METADATA_EXPLICIT_TARGET_PATTERN = re.compile(
    (
        r"\b(?:"
        r"metadatos|informaci[oó]n|detalles"
        r")\s+(?:de|del|de\s+la)\s+"
        r"(?:(?:(?:el|la|un|una|mi)\s+)?"
        r"(?:archivo|carpeta)\s+)?"
    ),
    re.IGNORECASE,
)


FILE_METADATA_SIZE_TARGET_PATTERN = re.compile(
    (
        r"\b(?:"
        r"cu[aá]nto\s+pesa|"
        r"tama[nñ]o\s+(?:de|del|de\s+la)|"
        r"peso\s+(?:de|del|de\s+la)"
        r")\s+"
    ),
    re.IGNORECASE,
)


FILE_METADATA_DATE_TARGET_PATTERN = re.compile(
    (
        r"\b(?:"
        r"cu[aá]ndo\s+fue\s+modificad[oa]|"
        r"fecha\s+de\s+modificaci[oó]n\s+"
        r"(?:de|del|de\s+la)|"
        r"[uú]ltima\s+modificaci[oó]n\s+"
        r"(?:de|del|de\s+la)"
        r")\s+"
    ),
    re.IGNORECASE,
)


FILE_METADATA_OBJECT_PREFIX_PATTERN = re.compile(
    (
        r"^(?:(?:el|la|un|una|mi)\s+)?"
        r"(?:archivo|carpeta)(?:\s+|$)"
    ),
    re.IGNORECASE,
)

FILE_READ_TEXT_GUIDANCE_MARKERS = (
    "como leer un archivo",
    "como puedo leer un archivo",
    "como leer archivos",
    "explicame como leer",
    "instrucciones para leer un archivo",
    "que significa leer un archivo",
)

FILE_READ_TEXT_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+"
            r"(?:vuelvas?\s+a\s+)?"
            r"(?:"
            r"leas|lee|leeme|"
            r"leer(?:lo|la|los|las)?"
            r")\b"
        ),
        re.IGNORECASE,
    ),
    re.compile(
        (
            r"\bsin\s+"
            r"(?:volver\s+a\s+)?"
            r"leer(?:lo|la|los|las)?\b"
        ),
        re.IGNORECASE,
    ),
    re.compile(
        (
            r"\bno\s+"
            r"(?:quiero|necesito)\s+que\s+"
            r"(?:(?:abras?|consultes?|revises?)"
            r"\s+(?:ni|o)\s+)?"
            r"(?:leas|leer)\b"
        ),
        re.IGNORECASE,
    ),
)


FILE_READ_TEXT_DIRECT_PATTERN = re.compile(
    (
        r"\b(?:"
        r"léeme|leeme|lee|leer"
        r")\s+"
        r"(?:(?:(?:el|la|un|una|mi)\s+)?"
        r"(?:archivo|documento)\s+)?"
    ),
    re.IGNORECASE,
)


FILE_READ_TEXT_CONTENT_PATTERN = re.compile(
    (
        r"\b(?:"
        r"muéstrame|muestrame|muestra|mostrar|"
        r"enséñame|ensename|enseña|ensena"
        r")\s+"
        r"(?:el\s+)?contenido\s+"
        r"(?:de|del|de\s+la)\s+"
        r"(?:(?:el|la|un|una|mi)\s+)?"
        r"(?:archivo|documento)\s+"
    ),
    re.IGNORECASE,
)


FILE_READ_TEXT_QUESTION_PATTERN = re.compile(
    (
        r"\b(?:qué|que)\s+"
        r"(?:dice|contiene)\s+"
        r"(?:(?:(?:el|la|un|una|mi)\s+)?"
        r"(?:archivo|documento)\s+)"
    ),
    re.IGNORECASE,
)


FILE_READ_TEXT_TARGET_PATTERNS = (
    FILE_READ_TEXT_DIRECT_PATTERN,
    FILE_READ_TEXT_CONTENT_PATTERN,
    FILE_READ_TEXT_QUESTION_PATTERN,
)

PROJECT_REGISTER_GUIDANCE_MARKERS = (
    "como registrar",
    "como puedo registrar",
    "como se registra",
    "como se puede registrar",
    "explicame como registrar",
    "instrucciones para registrar",
    "guia para registrar",
)


PROJECT_REGISTER_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+(?:quiero\s+)?(?:"
            r"registrar|agregar|añadir|anadir"
            r")\b"
        ),
        re.IGNORECASE,
    ),
    re.compile(
        (
            r"\bsin\s+(?:"
            r"registrar|agregar|añadir|anadir"
            r")\b"
        ),
        re.IGNORECASE,
    ),
)


PROJECT_REGISTER_PATH_PATTERNS = (
    re.compile(
        (
            r"\b(?:"
            r"registra|registre|registrar|"
            r"agrega|agregue|"
            r"añade|anade|añadir|anadir"
            r")\b"
            r".*?\b"
            r"(?:(?:la|una)\s+)?"
            r"carpeta\s+"
            r"(?P<path>.+?)"
            r"\s+como\s+(?:un\s+)?"
            r"proyecto\b"
            r"(?:\s*,?\s*por\s+favor)?"
            r"[.!?]*\s*$"
        ),
        re.IGNORECASE,
    ),
    re.compile(
        (
            r"\b(?:"
            r"registra|registre|registrar|"
            r"agrega|agregue|"
            r"añade|anade|añadir|anadir"
            r")\b"
            r".*?\b"
            r"como\s+(?:un\s+)?proyecto\s+"
            r"(?:(?:la|una)\s+)?"
            r"carpeta\s+"
            r"(?P<path>.+?)"
            r"(?:\s*,?\s*por\s+favor)?"
            r"[.!?]*\s*$"
        ),
        re.IGNORECASE,
    ),
)

PROJECT_LIST_GUIDANCE_MARKERS = (
    "como listar proyectos",
    "como listar los proyectos",
    "como consultar proyectos",
    "como consultar los proyectos",
    "como puedo ver los proyectos",
    "explicame como listar proyectos",
    "explicame como listar los proyectos",
    "instrucciones para listar proyectos",
    "instrucciones para listar los proyectos",
)

PROJECT_LIST_TARGET_MARKERS = (
    "mis proyectos",
    "los proyectos",
    "proyectos registrados",
    "proyectos activos",
    "lista de proyectos",
    "que proyectos",
    "cuales proyectos",
)

PROJECT_LIST_ACTION_MARKERS = (
    "lista",
    "listar",
    "muestra",
    "muestrame",
    "consulta",
    "consultar",
    "dame",
    "que proyectos",
    "cuales proyectos",
)

PROJECT_LIST_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+(?:quiero\s+(?:que\s+)?)?"
            r"(?:listar|lista|listes|mostrar|muestra|"
            r"muestres|consultar|consulta|consultes)\b"
        ),
        re.IGNORECASE,
    ),
)

NOTE_CREATE_GUIDANCE_MARKERS = (
    "como crear una nota",
    "como guardar una nota",
    "como puedo crear una nota",
    "como puedo guardar una nota",
    "explicame como crear una nota",
    "explicame como guardar una nota",
    "instrucciones para crear una nota",
    "guia para crear una nota",
)

NOTE_CREATE_ACTION_MARKERS = (
    "crea una nota",
    "crear una nota",
    "guarda una nota",
    "guardar una nota",
    "registra una nota",
    "registrar una nota",
    "anota lo siguiente",
    "anota esto",
    "toma nota de",
)

NOTE_CREATE_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+(?:quiero\s+(?:que\s+)?)?"
            r"(?:crear|crea|crees|guardar|guarda|guardes|"
            r"anotar|anota|anotes|registrar|registra|"
            r"registres)\b"
        ),
        re.IGNORECASE,
    ),
    re.compile(
        (
            r"\bsin\s+(?:crear|guardar|anotar|registrar)"
            r"\b"
        ),
        re.IGNORECASE,
    ),
)

NOTE_CREATE_ARGUMENT_PATTERNS = (
    re.compile(
        (
            r"\b(?:crea|crear|guarda|guardar|"
            r"registra|registrar)\s+una\s+nota\s+"
            r"(?:titulada|con\s+(?:el\s+)?"
            r"t[ií]tulo)\s+"
            r"(?P<title>.+?)\s+con\s+el\s+"
            r"contenido\s+(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        (
            r"\b(?:crea|crear|guarda|guardar|"
            r"registra|registrar)\s+una\s+nota"
            r"(?:\s+con\s+el\s+contenido\s+|"
            r"\s*:\s*)"
            r"(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        (
            r"\b(?:anota\s+lo\s+siguiente|"
            r"anota\s+esto|toma\s+nota\s+de)"
            r"\s*[:,]?\s*"
            r"(?P<content>.+?)\s*$"
        ),
        re.IGNORECASE | re.DOTALL,
    ),
)

NOTE_LIST_GUIDANCE_MARKERS = (
    "como listar mis notas",
    "como consultar mis notas",
    "como puedo ver mis notas",
    "explicame como listar las notas",
    "instrucciones para listar notas",
)

NOTE_LIST_TARGET_MARKERS = (
    "mis notas",
    "las notas",
    "notas guardadas",
    "notas internas",
    "lista de notas",
    "que notas",
    "cuales notas",
)

NOTE_LIST_ACTION_MARKERS = (
    "lista",
    "listar",
    "muestra",
    "muestrame",
    "consulta",
    "consultar",
    "dame",
    "que notas",
    "cuales notas",
)

NOTE_LIST_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+(?:quiero\s+(?:que\s+)?)?"
            r"(?:listar|lista|listes|mostrar|muestra|"
            r"muestres|consultar|consulta|consultes)\b"
        ),
        re.IGNORECASE,
    ),
)

NOTE_GET_GUIDANCE_MARKERS = (
    "como consultar una nota",
    "como recuperar una nota",
    "como puedo ver una nota",
    "explicame como consultar una nota",
)

NOTE_GET_ACTION_MARKERS = (
    "muestra",
    "muestrame",
    "consulta",
    "consultar",
    "lee",
    "leer",
    "recupera",
    "recuperar",
    "dame",
    "contenido",
    "abre",
)

NOTE_GET_NEGATION_PATTERNS = (
    re.compile(
        (
            r"\bno\s+(?:quiero\s+(?:que\s+)?)?"
            r"(?:mostrar|muestra|muestres|consultar|"
            r"consulta|consultes|leer|lee|recuperar|"
            r"recupera|abras|abre)\b"
        ),
        re.IGNORECASE,
    ),
)

NOTE_ID_PATTERN = re.compile(
    (
        r"\b[0-9a-f]{8}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{12}\b"
    ),
    re.IGNORECASE,
)

FILE_LIST_DIRECT_ACTION_MARKERS = (
    "lista",
    "listar",
    "enumera",
    "enumerar",
    "que hay",
)

FILE_LIST_SHOW_ACTION_MARKERS = (
    "muestra",
    "muestrame",
    "mostrar",
    "ensena",
    "ensename",
)

FILE_LIST_OBJECT_MARKERS = (
    "contenido",
    "archivos",
    "carpeta",
    "carpetas",
    "elementos",
)

FILE_LIST_GUIDANCE_MARKERS = (
    "como listar",
    "como puedo listar",
    "como mostrar archivos",
    "explicame como listar",
    "instrucciones para listar",
)

FILE_SUBDIRECTORY_PREFIX_PATTERN = re.compile(
    r"\b(?:subcarpeta|carpeta)\s+",
    re.IGNORECASE,
)

FILE_SUBDIRECTORY_DESKTOP_SUFFIX_PATTERN = re.compile(
    (
        r"(?:del escritorio|de mi escritorio|"
        r"en el escritorio|en mi escritorio)"
    ),
    re.IGNORECASE,
)

FILE_SUBDIRECTORY_TRAILING_DESKTOP_PATTERN = re.compile(
    (
        r"\s+(?:del escritorio|de mi escritorio|"
        r"en el escritorio|en mi escritorio)$"
    ),
    re.IGNORECASE,
)

INVALID_SUBDIRECTORY_CHARACTERS = frozenset(
    '<>:"/\\|?*'
)

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{index}" for index in range(1, 10)),
        *(f"lpt{index}" for index in range(1, 10)),
    }
)

MAX_SUBDIRECTORY_NAME_LENGTH = 255

DIAGNOSTIC_TARGET_MARKERS = (
    "autoanalisis",
    "autodiagnostico",
    "diagnostico completo",
    "revision completa del sistema",
    "comprobacion completa del sistema",
    "analisis completo del sistema",
    "verifica que todo funcione",
    "verifica que todo este funcionando",
    "comprueba que todo funcione",
    "comprueba que todo este funcionando",
    "revisa que todo funcione",
    "revisa que todo este funcionando",
)

DIAGNOSTIC_REQUEST_MARKERS = (
    "puedes hacer",
    "podrias hacer",
)

AFFIRMATIVE_RESPONSE_MARKERS = (
    "si",
    "claro",
    "adelante",
    "hazlo",
    "procede",
    "de acuerdo",
    "por supuesto",
)

ASSISTANT_TOOL_OFFER_MARKERS = (
    "quieres que",
    "deseas que",
    "puedo consultar",
    "puedo utilizar",
    "puedo comprobar",
    "te muestre",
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

def _contains_phrase(
    text: str,
    phrase: str,
) -> bool:
    pattern = (
        rf"(?<![a-z0-9])"
        rf"{re.escape(phrase)}"
        rf"(?![a-z0-9])"
    )

    return re.search(pattern, text) is not None


def requested_application_id(
    message: str,
) -> str | None:
    normalized = _normalize_text(message)
    matches = {
        application_id
        for application_id, aliases
        in APPLICATION_ALIASES.items()
        if any(
            _contains_phrase(normalized, alias)
            for alias in aliases
        )
    }

    if len(matches) != 1:
        return None

    return next(iter(matches))

def _is_affirmative_response(message: str) -> bool:
    normalized = _normalize_text(message)

    return any(
        normalized == marker
        or normalized.startswith(f"{marker} ")
        or normalized.startswith(f"{marker},")
        for marker in AFFIRMATIVE_RESPONSE_MARKERS
    )

def requests_lifecycle_rest(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        LIFECYCLE_REST_NEGATION_MARKERS,
    ):
        return False

    if _contains_any(
        normalized,
        LIFECYCLE_REST_GUIDANCE_MARKERS,
    ):
        return False

    return any(
        _contains_phrase(
            normalized,
            marker,
        )
        for marker in LIFECYCLE_REST_ACTION_MARKERS
    )

def requests_lifecycle_rest_guidance(
    message: str,
) -> bool:
    normalized_message = _normalize_text(message)

    if _contains_any(
        normalized_message,
        LIFECYCLE_REST_NEGATION_MARKERS,
    ):
        return False

    return _contains_any(
        normalized_message,
        LIFECYCLE_REST_GUIDANCE_MARKERS,
    )

def requests_application_open(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        APPLICATION_OPEN_GUIDANCE_MARKERS,
    ):
        return False

    application_id = requested_application_id(
        message
    )
    has_open_action = any(
        _contains_phrase(normalized, marker)
        for marker in APPLICATION_OPEN_ACTION_MARKERS
    )

    return (
        application_id is not None
        and has_open_action
    )

def requests_application_focus(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        APPLICATION_FOCUS_GUIDANCE_MARKERS,
    ):
        return False

    application_id = requested_application_id(
        message
    )

    has_direct_action = any(
        _contains_phrase(normalized, marker)
        for marker
        in APPLICATION_FOCUS_DIRECT_ACTION_MARKERS
    )

    has_position_action = any(
        _contains_phrase(normalized, marker)
        for marker
        in APPLICATION_FOCUS_POSITION_ACTION_MARKERS
    )
    has_position_target = any(
        _contains_phrase(normalized, marker)
        for marker
        in APPLICATION_FOCUS_POSITION_MARKERS
    )

    has_focus_action = (
        has_direct_action
        or (
            has_position_action
            and has_position_target
        )
    )

    return (
        application_id is not None
        and has_focus_action
    )

def _strip_file_list_request_suffix(
    value: str,
) -> str:
    candidate = value.strip()

    candidate = re.sub(
        r"[.!?]+\s*$",
        "",
        candidate,
    ).strip()

    candidate = re.sub(
        r",?\s+por favor\s*$",
        "",
        candidate,
        flags=re.IGNORECASE,
    ).strip()

    candidate = re.sub(
        r"[.!?]+\s*$",
        "",
        candidate,
    ).strip()

    return candidate


def _is_safe_direct_subdirectory_name(
    value: str,
) -> bool:
    if (
        not value
        or len(value) > MAX_SUBDIRECTORY_NAME_LENGTH
        or value in {".", ".."}
    ):
        return False

    if value.endswith((".", " ")):
        return False

    if any(
        ord(character) < 32
        for character in value
    ):
        return False

    if any(
        character in INVALID_SUBDIRECTORY_CHARACTERS
        for character in value
    ):
        return False

    base_name = value.split(".", 1)[0].casefold()

    return base_name not in WINDOWS_RESERVED_NAMES


def _requested_direct_subdirectory(
    message: str,
) -> str | None:
    matches = list(
        FILE_SUBDIRECTORY_PREFIX_PATTERN.finditer(
            message
        )
    )

    if len(matches) != 1:
        return None

    remainder = message[matches[0].end():]
    remainder = _strip_file_list_request_suffix(
        remainder
    )

    if not remainder:
        return None

    quote_pairs = {
        '"': '"',
        "“": "”",
        "«": "»",
    }
    opening_quote = remainder[0]

    if opening_quote in quote_pairs:
        closing_quote = quote_pairs[opening_quote]
        closing_index = remainder.find(
            closing_quote,
            1,
        )

        if closing_index == -1:
            return None

        name = remainder[1:closing_index].strip()
        trailing_text = (
            remainder[closing_index + 1:]
            .strip()
        )

        if (
            trailing_text
            and FILE_SUBDIRECTORY_DESKTOP_SUFFIX_PATTERN
            .fullmatch(trailing_text)
            is None
        ):
            return None
    else:
        suffix_match = (
            FILE_SUBDIRECTORY_TRAILING_DESKTOP_PATTERN
            .search(remainder)
        )

        if suffix_match is not None:
            remainder = remainder[
                :suffix_match.start()
            ].rstrip()

        name = remainder.strip()
        normalized_name = _normalize_text(name)

        if (
            " y " in normalized_name
            or " o " in normalized_name
        ):
            return None

    if not _is_safe_direct_subdirectory_name(name):
        return None

    return name


def _has_file_list_action(
    normalized: str,
) -> bool:
    has_direct_action = any(
        _contains_phrase(normalized, marker)
        for marker
        in FILE_LIST_DIRECT_ACTION_MARKERS
    )
    has_show_action = any(
        _contains_phrase(normalized, marker)
        for marker
        in FILE_LIST_SHOW_ACTION_MARKERS
    )
    has_listing_object = any(
        _contains_phrase(normalized, marker)
        for marker in FILE_LIST_OBJECT_MARKERS
    )

    return (
        has_direct_action
        or (
            has_show_action
            and has_listing_object
        )
    )

def has_file_list_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    # Una solicitud explícita de metadatos no debe
    # interpretarse también como listado de carpeta.
    if (
        has_file_metadata_intent(message)
        or has_file_read_text_intent(message)
    ):
        return False

    if _contains_any(
        normalized,
        FILE_LIST_GUIDANCE_MARKERS,
    ):
        return False

    if not _has_file_list_action(normalized):
        return False

    has_desktop_target = any(
        _contains_phrase(normalized, marker)
        for marker in DESKTOP_ROOT_MARKERS
    )

    has_subdirectory_reference = (
        FILE_SUBDIRECTORY_PREFIX_PATTERN.search(
            message
        )
        is not None
    )

    return (
        has_desktop_target
        or has_subdirectory_reference
    )

def requested_file_list_arguments(
    message: str,
) -> dict[str, str] | None:
    normalized = _normalize_text(message)

    # Evita que una consulta de metadatos active
    # las restricciones de files.list_directory.
    if (
        has_file_metadata_intent(message)
        or has_file_read_text_intent(message)
    ):
        return None

    if _contains_any(
        normalized,
        FILE_LIST_GUIDANCE_MARKERS,
    ):
        return None

    if not _has_file_list_action(normalized):
        return None

    has_subdirectory_reference = (
        FILE_SUBDIRECTORY_PREFIX_PATTERN.search(
            message
        )
        is not None
    )

    if has_subdirectory_reference:
        relative_path = (
            _requested_direct_subdirectory(
                message
            )
        )

        if relative_path is None:
            return None
    else:
        has_desktop_target = any(
            _contains_phrase(
                normalized,
                marker,
            )
            for marker in DESKTOP_ROOT_MARKERS
        )

        if not has_desktop_target:
            return None

        relative_path = "."

    return {
        "root_id": "desktop",
        "relative_path": relative_path,
    }


def requests_file_list_directory(
    message: str,
) -> bool:
    return (
        requested_file_list_arguments(message)
        is not None
    )

def _strip_file_search_suffix(
    value: str,
) -> str:
    candidate = value.strip()

    candidate = re.sub(
        r"[.!?]+\s*$",
        "",
        candidate,
    ).strip()

    candidate = re.sub(
        r",?\s+por favor\s*$",
        "",
        candidate,
        flags=re.IGNORECASE,
    ).strip()

    candidate = re.sub(
        r"[.!?]+\s*$",
        "",
        candidate,
    ).strip()

    candidate = (
        FILE_SEARCH_DESKTOP_SUFFIX_PATTERN.sub(
            "",
            candidate,
        ).strip()
    )

    return candidate.rstrip(" ,;:").strip()


def _unwrap_file_search_quotes(
    value: str,
) -> str | None:
    quote_pairs = {
        '"': '"',
        "“": "”",
        "«": "»",
    }

    if not value:
        return None

    opening_quote = value[0]

    if opening_quote in quote_pairs:
        expected_closing = quote_pairs[
            opening_quote
        ]

        if not value.endswith(
            expected_closing
        ):
            return None

        value = value[
            1:-len(expected_closing)
        ].strip()

    elif any(
        quote in value
        for quote in (
            '"',
            "“",
            "”",
            "«",
            "»",
        )
    ):
        return None

    return value or None


def _is_safe_file_search_query(
    value: str,
) -> bool:
    if (
        not value
        or len(value) > MAX_FILE_SEARCH_QUERY_LENGTH
        or value in {".", ".."}
    ):
        return False

    if any(
        ord(character) < 32
        for character in value
    ):
        return False

    if any(
        character in INVALID_SUBDIRECTORY_CHARACTERS
        for character in value
    ):
        return False

    if not any(
        character.isalnum()
        for character in value
    ):
        return False

    return True


def _requested_file_search_query(
    message: str,
) -> str | None:
    action_matches = list(
        FILE_SEARCH_ACTION_PATTERN.finditer(
            message
        )
    )

    if len(action_matches) != 1:
        return None

    candidate = message[
        action_matches[0].end():
    ]

    candidate = _strip_file_search_suffix(
        candidate
    )

    candidate = FILE_SEARCH_DETERMINER_PATTERN.sub(
        "",
        candidate,
        count=1,
    ).strip()

    candidate = FILE_SEARCH_OBJECT_PATTERN.sub(
        "",
        candidate,
        count=1,
    ).strip()

    candidate = FILE_SEARCH_NAMING_PATTERN.sub(
        "",
        candidate,
        count=1,
    ).strip()

    query = _unwrap_file_search_quotes(
        candidate
    )

    if (
        query is None
        or not _is_safe_file_search_query(query)
    ):
        return None

    return query


def has_file_search_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        FILE_SEARCH_GUIDANCE_MARKERS,
    ):
        return False

    has_search_action = any(
        _contains_phrase(
            normalized,
            marker,
        )
        for marker in FILE_SEARCH_ACTION_MARKERS
    )

    if not has_search_action:
        return False

    has_desktop_target = any(
        _contains_phrase(
            normalized,
            marker,
        )
        for marker in DESKTOP_ROOT_MARKERS
    )

    has_file_target = any(
        _contains_phrase(
            normalized,
            marker,
        )
        for marker in FILE_SEARCH_OBJECT_MARKERS
    )

    return (
        has_desktop_target
        or has_file_target
    )


def requested_file_search_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_file_search_intent(message):
        return None

    query = _requested_file_search_query(
        message
    )

    if query is None:
        return None

    return {
        "root_id": "desktop",
        "query": query,
    }


def requests_file_search(
    message: str,
) -> bool:
    return (
        requested_file_search_arguments(message)
        is not None
    )

def _requested_file_metadata_path(
    message: str,
) -> str | None:
    target_matches = []

    for pattern in (
        FILE_METADATA_EXPLICIT_TARGET_PATTERN,
        FILE_METADATA_SIZE_TARGET_PATTERN,
        FILE_METADATA_DATE_TARGET_PATTERN,
    ):
        target_matches.extend(
            pattern.finditer(message)
        )

    if len(target_matches) != 1:
        return None

    target_match = target_matches[0]

    candidate = message[
        target_match.end():
    ]

    candidate = _strip_file_search_suffix(
        candidate
    )

    candidate = (
        FILE_METADATA_OBJECT_PREFIX_PATTERN.sub(
            "",
            candidate,
            count=1,
        ).strip()
    )

    candidate = _unwrap_file_search_quotes(
        candidate
    )

    if candidate is None:
        return None

    normalized_candidate = _normalize_text(
        candidate
    )

    if normalized_candidate in {
        "escritorio",
        "mi escritorio",
        "el escritorio",
    }:
        return "."

    if normalized_candidate in {
        "archivo",
        "carpeta",
        "documento",
    }:
        return None

    if (
        " y " in normalized_candidate
        or " o " in normalized_candidate
    ):
        return None

    try:
        normalized_path = (
            normalize_relative_path(candidate)
        )
    except (
        ValueError,
        PermissionError,
    ):
        return None

    return normalized_path


def has_file_metadata_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        FILE_METADATA_GUIDANCE_MARKERS,
    ):
        return False

    has_metadata_context = _contains_any(
        normalized,
        FILE_METADATA_CONTEXT_MARKERS,
    )

    if not has_metadata_context:
        return False

    has_request = (
        _contains_any(
            normalized,
            REQUEST_MARKERS,
        )
        or _contains_any(
            normalized,
            FILE_METADATA_DIRECT_QUESTION_MARKERS,
        )
    )

    return has_request


def requested_file_metadata_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_file_metadata_intent(message):
        return None

    relative_path = (
        _requested_file_metadata_path(
            message
        )
    )

    if relative_path is None:
        return None

    return {
        "root_id": "desktop",
        "relative_path": relative_path,
    }


def requests_file_metadata(
    message: str,
) -> bool:
    return (
        requested_file_metadata_arguments(message)
        is not None
    )

def _requested_file_read_text_path(
    message: str,
) -> str | None:
    target_matches = []

    for pattern in FILE_READ_TEXT_TARGET_PATTERNS:
        target_matches.extend(
            pattern.finditer(message)
        )

    if len(target_matches) != 1:
        return None

    target_match = target_matches[0]

    candidate = message[
        target_match.end():
    ]

    candidate = _strip_file_search_suffix(
        candidate
    )

    candidate = _unwrap_file_search_quotes(
        candidate
    )

    if candidate is None:
        return None

    normalized_candidate = _normalize_text(
        candidate
    )

    if normalized_candidate in {
        "archivo",
        "documento",
        "texto",
        "un archivo",
        "un documento",
    }:
        return None

    if (
        " y " in normalized_candidate
        or " o " in normalized_candidate
    ):
        return None

    try:
        normalized_path = (
            normalize_relative_path(candidate)
        )
    except (
        ValueError,
        PermissionError,
    ):
        return None

    if normalized_path == ".":
        return None

    extension = PurePosixPath(
        normalized_path
    ).suffix.casefold()

    if extension not in ALLOWED_TEXT_EXTENSIONS:
        return None

    return normalized_path


def has_file_read_text_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        FILE_READ_TEXT_GUIDANCE_MARKERS,
    ):
        return False

    has_negated_read_action = any(
        pattern.search(normalized) is not None
        for pattern
        in FILE_READ_TEXT_NEGATION_PATTERNS
    )

    if has_negated_read_action:
        return False

    return any(
        pattern.search(message) is not None
        for pattern
        in FILE_READ_TEXT_TARGET_PATTERNS
    )


def requested_file_read_text_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_file_read_text_intent(message):
        return None

    relative_path = (
        _requested_file_read_text_path(
            message
        )
    )

    if relative_path is None:
        return None

    return {
        "root_id": "desktop",
        "relative_path": relative_path,
    }

def has_project_register_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        PROJECT_REGISTER_GUIDANCE_MARKERS,
    ):
        return False

    if any(
        pattern.search(message) is not None
        for pattern
        in PROJECT_REGISTER_NEGATION_PATTERNS
    ):
        return False

    matches = [
        match
        for pattern
        in PROJECT_REGISTER_PATH_PATTERNS
        for match in pattern.finditer(message)
    ]

    return len(matches) == 1


def _requested_project_path(
    message: str,
) -> str | None:
    matches = [
        match
        for pattern
        in PROJECT_REGISTER_PATH_PATTERNS
        for match in pattern.finditer(message)
    ]

    if len(matches) != 1:
        return None

    candidate = matches[0].group(
        "path"
    ).strip()

    candidate = _strip_file_search_suffix(
        candidate
    )

    was_quoted = (
        bool(candidate)
        and candidate[0] in {
            '"',
            "“",
            "«",
        }
    )

    candidate = _unwrap_file_search_quotes(
        candidate
    )

    if candidate is None:
        return None

    normalized_candidate = _normalize_text(
        candidate
    )

    if (
        not was_quoted
        and (
            " y " in normalized_candidate
            or " o " in normalized_candidate
        )
    ):
        return None

    try:
        relative_path = normalize_relative_path(
            candidate
        )
    except (
        PermissionError,
        ValueError,
    ):
        return None

    if relative_path == ".":
        return None

    return relative_path


def requested_project_register_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_project_register_intent(message):
        return None

    relative_path = _requested_project_path(
        message
    )

    if relative_path is None:
        return None

    project_name = PurePosixPath(
        relative_path
    ).name.strip()

    if (
        not project_name
        or len(project_name) > 120
    ):
        return None

    return {
        "name": project_name,
        "root_id": "desktop",
        "relative_path": relative_path,
    }


def requests_project_register(
    message: str,
) -> bool:
    return (
        requested_project_register_arguments(
            message
        )
        is not None
    )

def has_project_list_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        PROJECT_LIST_GUIDANCE_MARKERS,
    ):
        return False

    if any(
        pattern.search(message) is not None
        for pattern
        in PROJECT_LIST_NEGATION_PATTERNS
    ):
        return False

    has_target = any(
        _contains_phrase(normalized, marker)
        for marker
        in PROJECT_LIST_TARGET_MARKERS
    )
    has_action = _contains_any(
        normalized,
        PROJECT_LIST_ACTION_MARKERS,
    )

    return has_target and has_action


def requests_project_list(
    message: str,
) -> bool:
    return has_project_list_intent(message)

def has_note_create_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        NOTE_CREATE_GUIDANCE_MARKERS,
    ):
        return False

    if any(
        pattern.search(message) is not None
        for pattern in NOTE_CREATE_NEGATION_PATTERNS
    ):
        return False

    return any(
        _contains_phrase(normalized, marker)
        for marker in NOTE_CREATE_ACTION_MARKERS
    )


def requests_note_create(
    message: str,
) -> bool:
    return has_note_create_intent(message)

def requested_note_create_arguments(
    message: str,
) -> dict[str, str] | None:
    if not has_note_create_intent(message):
        return None

    for pattern in NOTE_CREATE_ARGUMENT_PATTERNS:
        match = pattern.search(message)

        if match is None:
            continue

        groups = match.groupdict()
        content = str(
            groups.get("content") or ""
        ).strip()

        if not content:
            return None

        arguments = {
            "content": content,
        }

        title_value = groups.get("title")

        if title_value is not None:
            title = title_value.strip()

            if not title:
                return None

            arguments["title"] = title

        return arguments

    return None


def requests_persistent_memory(
    message: str,
) -> bool:
    return has_memory_remember_intent(message)

def requests_memory_list(
    message: str,
) -> bool:
    return has_memory_list_intent(message)


def requests_memory_inspect(
    message: str,
) -> bool:
    return has_memory_inspect_intent(message)

def has_note_list_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        NOTE_LIST_GUIDANCE_MARKERS,
    ):
        return False

    if any(
        pattern.search(message) is not None
        for pattern in NOTE_LIST_NEGATION_PATTERNS
    ):
        return False

    has_target = any(
        _contains_phrase(normalized, marker)
        for marker in NOTE_LIST_TARGET_MARKERS
    )
    has_action = _contains_any(
        normalized,
        NOTE_LIST_ACTION_MARKERS,
    )

    return has_target and has_action


def requests_note_list(
    message: str,
) -> bool:
    return has_note_list_intent(message)


def has_note_get_intent(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    if _contains_any(
        normalized,
        NOTE_GET_GUIDANCE_MARKERS,
    ):
        return False

    if any(
        pattern.search(message) is not None
        for pattern in NOTE_GET_NEGATION_PATTERNS
    ):
        return False

    has_note_target = _contains_phrase(
        normalized,
        "nota",
    )
    has_query_action = _contains_any(
        normalized,
        NOTE_GET_ACTION_MARKERS,
    )
    has_note_id = (
        NOTE_ID_PATTERN.search(message)
        is not None
    )

    return (
        has_note_target
        and has_query_action
        and has_note_id
    )

def requested_note_id(
    message: str,
) -> str | None:
    if not has_note_get_intent(message):
        return None

    match = NOTE_ID_PATTERN.search(message)

    if match is None:
        return None

    return match.group(0).lower()

def requests_note_get(
    message: str,
) -> bool:
    return has_note_get_intent(message)

def requests_file_read_text(
    message: str,
) -> bool:
    return (
        requested_file_read_text_arguments(
            message
        )
        is not None
    )

def requests_application_status(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    has_target = any(
        _contains_phrase(normalized, marker)
        for marker in APPLICATION_TARGET_MARKERS
    )
    has_state_context = _contains_any(
        normalized,
        APPLICATION_STATE_MARKERS,
    )
    has_request = (
        _contains_any(
            normalized,
            REQUEST_MARKERS,
        )
        or _contains_any(
            normalized,
            APPLICATION_QUERY_MARKERS,
        )
    )

    return (
        has_target
        and has_state_context
        and has_request
    )

def requests_system_diagnostics(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    has_target = _contains_any(
        normalized,
        DIAGNOSTIC_TARGET_MARKERS,
    )
    has_request = (
        _contains_any(
            normalized,
            REQUEST_MARKERS,
        )
        or _contains_any(
            normalized,
            DIAGNOSTIC_REQUEST_MARKERS,
        )
    )

    return has_target and has_request

def requests_system_processes(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    has_target = _contains_any(
        normalized,
        PROCESS_TARGET_MARKERS,
    )
    has_process_context = _contains_any(
        normalized,
        PROCESS_STATE_MARKERS,
    )
    has_request = _contains_any(
        normalized,
        REQUEST_MARKERS,
    )

    return (
        has_target
        and has_process_context
        and has_request
    )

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

def requests_system_recent_errors(
    message: str,
) -> bool:
    normalized = _normalize_text(message)

    has_target = _contains_any(
        normalized,
        RECENT_ERROR_TARGET_MARKERS,
    )
    has_request = (
        _contains_any(
            normalized,
            REQUEST_MARKERS,
        )
        or _contains_any(
            normalized,
            RECENT_ERROR_QUERY_MARKERS,
        )
    )

    return has_target and has_request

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

def _select_requested_tool(
    message: str,
) -> tuple[str, ...]:
    if requests_system_diagnostics(message):
        return (SYSTEM_DIAGNOSTICS_TOOL_NAME,)

    if requests_system_recent_errors(message):
        return (SYSTEM_RECENT_ERRORS_TOOL_NAME,)

    if requests_system_gpu(message):
        return (SYSTEM_GPU_TOOL_NAME,)

    if requests_project_register(message):
        return (PROJECT_REGISTER_TOOL_NAME,)

    if requests_project_list(message):
        return (PROJECT_LIST_TOOL_NAME,)

    if requests_persistent_memory(message):
        return (MEMORY_REMEMBER_TOOL_NAME,)

    if requests_memory_inspect(message):
        return (MEMORY_INSPECT_TOOL_NAME,)

    if requests_memory_list(message):
        return (MEMORY_LIST_TOOL_NAME,)

    if requests_note_create(message):
        return (NOTE_CREATE_TOOL_NAME,)

    if requests_note_get(message):
        return (NOTE_GET_TOOL_NAME,)

    if requests_note_list(message):
        return (NOTE_LIST_TOOL_NAME,)

    if requests_file_read_text(message):
        return (FILE_READ_TEXT_TOOL_NAME,)

    if requests_file_metadata(message):
        return (FILE_METADATA_TOOL_NAME,)

    if requests_file_search(message):
        return (FILE_SEARCH_TOOL_NAME,)

    if requests_file_list_directory(message):
        return (FILE_LIST_DIRECTORY_TOOL_NAME,)

    if requests_application_focus(message):
        return (APPLICATION_FOCUS_TOOL_NAME,)

    if requests_application_open(message):
        return (APPLICATION_OPEN_TOOL_NAME,)

    if requests_application_status(message):
        return (APPLICATION_STATUS_TOOL_NAME,)

    if requests_system_processes(message):
        return (SYSTEM_PROCESSES_TOOL_NAME,)

    if requests_system_resources(message):
        return (SYSTEM_RESOURCES_TOOL_NAME,)

    if requests_system_status(message):
        return (SYSTEM_STATUS_TOOL_NAME,)

    return ()

def select_tool_names(
    messages: Sequence[ConversationMessage],
) -> tuple[str, ...]:
    if not messages:
        return ()

    latest_message = messages[-1]

    if latest_message.role != "user":
        return ()

    direct_selection = _select_requested_tool(
        latest_message.content
    )

    if direct_selection:
        return direct_selection

    if (
        len(messages) < 3
        or not _is_affirmative_response(
            latest_message.content
        )
    ):
        return ()

    assistant_offer = messages[-2]
    original_request = messages[-3]

    if (
        assistant_offer.role != "assistant"
        or original_request.role != "user"
    ):
        return ()

    normalized_offer = _normalize_text(
        assistant_offer.content
    )

    if not _contains_any(
        normalized_offer,
        ASSISTANT_TOOL_OFFER_MARKERS,
    ):
        return ()

    return _select_requested_tool(
        original_request.content
    )