import json
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from .memory.conversation_context import (
    memory_conversation_context_service,
)

from .memory.remember_proposal import (
    prepare_memory_remember_arguments,
)

from .memory.read_replies import (
    MEMORY_READ_CONTENT_START,
    MEMORY_READ_CONTENT_END,
    MEMORY_READ_CONTEXT_PLACEHOLDER,
    build_memory_inspect_reply,
    build_memory_list_reply,
    is_memory_read_reply,
)

from .ollama_client import OllamaError, OllamaTurn, ollama_client
from .schemas import (
    ChatResponse,
    ChatToolActivity,
    ConversationMessage,
)
from .tools.contracts import (
    ToolAvailability,
    ToolCallProposal,
)
from .tools.registry import tool_registry
from .tools.runtime import (
    ToolRunResult,
    ToolRunStatus,
    tool_runtime,
)

from .config import AUTHORIZED_APPLICATIONS

from .tool_intent_router import (
    has_file_list_intent,
    has_file_metadata_intent,
    has_file_read_text_intent,
    has_file_search_intent,
    has_project_register_intent,
    requested_application_id,
    requested_file_list_arguments,
    requested_file_metadata_arguments,
    requested_file_read_text_arguments,
    requested_file_search_arguments,
    requested_project_register_arguments,
    requested_note_create_arguments,
    requested_note_id,
    requested_memory_inspect_arguments,
    requested_memory_list_arguments,
    requests_persistent_memory,
    requests_lifecycle_rest,
    requests_lifecycle_rest_guidance,
    select_tool_names,
)

MAX_TOOL_CALLS_PER_MESSAGE = 1

SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"

SYSTEM_RESOURCES_TOOL_NAME = "system.inspect_resources"
SYSTEM_GPU_TOOL_NAME = "system.inspect_gpu"
BYTES_PER_GIB = 1024 ** 3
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


FILE_READ_CONTENT_START = (
    "— INICIO DEL CONTENIDO NO CONFIABLE —"
)
FILE_READ_CONTENT_END = (
    "— FIN DEL CONTENIDO NO CONFIABLE —"
)

FILE_READ_CONTEXT_PLACEHOLDER = (
    "NARA mostró el contenido verificado de un "
    "archivo de texto. El contenido del archivo se "
    "omitió de este contexto conversacional por "
    "seguridad."
)

NOTE_CONTENT_START = (
    "— INICIO DEL CONTENIDO DE NOTAS NO CONFIABLE —"
)
NOTE_CONTENT_END = (
    "— FIN DEL CONTENIDO DE NOTAS NO CONFIABLE —"
)

NOTE_CONTEXT_PLACEHOLDER = (
    "NARA mostró información verificada de sus notas "
    "internas. Los títulos y contenidos se omitieron "
    "de este contexto conversacional por seguridad."
)

MEMORY_CONTENT_START = (
    "— INICIO DE LA MEMORIA PROPUESTA —"
)
MEMORY_CONTENT_END = (
    "— FIN DE LA MEMORIA PROPUESTA —"
)

DIAGNOSTIC_CHECK_NAMES = {
    "status": "Componentes básicos",
    "resources": "Recursos",
    "gpu": "Procesadores gráficos",
    "processes": "Procesos de NARA",
    "recent_errors": "Fallos internos",
}

HIGH_USAGE_PERCENT = 90.0

def _build_system_status_reply(
    data: dict[str, Any],
) -> str:
    components = (
        (
            "Núcleo local",
            data.get("core_online") is True,
        ),
        (
            "Ollama",
            data.get("ollama_online") is True,
        ),
        (
            "SQLite",
            data.get("database_online") is True,
        ),
    )

    component_lines = [
        (
            f"• {name}: "
            f"{'Disponible' if available else 'No disponible'}"
        )
        for name, available in components
    ]

    if all(available for _, available in components):
        conclusion = (
            "Los tres componentes comprobados respondieron "
            "correctamente."
        )
    else:
        conclusion = (
            "Uno o más de los componentes comprobados no "
            "están disponibles."
        )

    return "\n".join(
        [
            (
                "Comprobé los componentes cubiertos por "
                "el diagnóstico actual:"
            ),
            "",
            *component_lines,
            "",
            conclusion,
            (
                "Esta comprobación no evalúa todas las "
                "herramientas, procesos o posibles errores "
                "internos de NARA."
            ),
        ]
    )

def _format_decimal(
    value: int | float,
) -> str:
    return f"{float(value):.1f}".replace(".", ",")


def _format_gib(
    value: int,
) -> str:
    return _format_decimal(value / BYTES_PER_GIB)


def _build_system_resources_reply(
    data: dict[str, Any],
) -> str:
    cpu = data["cpu"]
    memory = data["memory"]
    storage = data["storage"]

    return "\n".join(
        [
            (
                "Realicé una medición puntual de los "
                "recursos del equipo:"
            ),
            "",
            (
                "• CPU: "
                f"{_format_decimal(cpu['usage_percent'])} % "
                "de uso"
            ),
            (
                "  Núcleos: "
                f"{cpu['physical_cores']} físicos y "
                f"{cpu['logical_cores']} lógicos"
            ),
            "",
            (
                "• RAM: "
                f"{_format_decimal(memory['used_percent'])} % "
                "de uso"
            ),
            (
                f"  {_format_gib(memory['available_bytes'])} GiB "
                "disponibles de "
                f"{_format_gib(memory['total_bytes'])} GiB"
            ),
            "",
            (
                "• Almacenamiento principal "
                f"({storage['path']}): "
                f"{_format_decimal(storage['used_percent'])} % "
                "usado"
            ),
            (
                f"  {_format_gib(storage['free_bytes'])} GiB "
                "libres de "
                f"{_format_gib(storage['total_bytes'])} GiB"
            ),
            "",
            (
                "Estos valores corresponden al momento de la "
                "captura y pueden cambiar."
            ),
        ]
    )

def _format_optional_decimal(
    value: Any,
    unit: str,
) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
    ):
        return "No disponible"

    return f"{_format_decimal(value)} {unit}"


def _format_optional_integer(
    value: Any,
    unit: str,
) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        return "No disponible"

    return f"{value} {unit}"


def _format_windows_memory(
    value: Any,
) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        return "No disponible"

    return f"{_format_gib(value)} GiB"


def _build_system_gpu_reply(
    data: dict[str, Any],
) -> str:
    adapters = data.get("adapters", [])
    nvidia_smi = data.get("nvidia_smi", {})

    lines = [
        "Inventario de adaptadores detectado por Windows:",
        "",
    ]

    if adapters:
        for index, adapter in enumerate(adapters):
            if index > 0:
                lines.append("")

            name = (
                adapter.get("name")
                or "Adaptador sin nombre"
            )
            vendor = str(
                adapter.get("vendor", "unknown")
            ).upper()
            windows_memory = _format_windows_memory(
                adapter.get(
                    "windows_reported_memory_bytes"
                )
            )
            windows_driver = (
                adapter.get("driver_version")
                or "No disponible"
            )
            video_processor = (
                adapter.get("video_processor")
                or "No disponible"
            )

            lines.extend(
                [
                    f"• {name} ({vendor})",
                    (
                        "  Memoria reportada por Windows: "
                        f"{windows_memory}"
                    ),
                    (
                        "  Controlador de Windows: "
                        f"{windows_driver}"
                    ),
                    (
                        "  Procesador gráfico: "
                        f"{video_processor}"
                    ),
                ]
            )
    else:
        lines.append(
            "Windows no devolvió adaptadores gráficos."
        )

    lines.append("")

    provider_status = nvidia_smi.get("status")
    nvidia_gpus = nvidia_smi.get("gpus", [])

    if provider_status == "success" and nvidia_gpus:
        lines.extend(
            [
                (
                    "Métricas dinámicas proporcionadas "
                    "por NVIDIA:"
                ),
                "",
            ]
        )

        for index, gpu in enumerate(nvidia_gpus):
            if index > 0:
                lines.append("")

            gpu_name = (
                gpu.get("name")
                or "GPU NVIDIA"
            )
            gpu_index = gpu.get("index")
            nvidia_driver = (
                gpu.get("driver_version")
                or "No disponible"
            )
            utilization = _format_optional_decimal(
                gpu.get("utilization_percent"),
                "%",
            )
            memory_total = _format_optional_integer(
                gpu.get("memory_total_mib"),
                "MiB",
            )
            memory_used = _format_optional_integer(
                gpu.get("memory_used_mib"),
                "MiB",
            )
            memory_free = _format_optional_integer(
                gpu.get("memory_free_mib"),
                "MiB",
            )
            temperature = _format_optional_decimal(
                gpu.get("temperature_c"),
                "°C",
            )
            power_draw = _format_optional_decimal(
                gpu.get("power_draw_w"),
                "W",
            )

            index_text = (
                f", índice {gpu_index}"
                if (
                    isinstance(gpu_index, int)
                    and not isinstance(gpu_index, bool)
                )
                else ""
            )

            lines.extend(
                [
                    f"• {gpu_name}{index_text}",
                    (
                        "  Controlador informado por NVIDIA: "
                        f"{nvidia_driver}"
                    ),
                    f"  Uso: {utilization}",
                    f"  VRAM total: {memory_total}",
                    f"  VRAM usada: {memory_used}",
                    f"  VRAM libre: {memory_free}",
                    f"  Temperatura: {temperature}",
                    f"  Consumo actual: {power_draw}",
                ]
            )

        lines.extend(
            [
                "",
                (
                    "Estas métricas son lecturas puntuales "
                    "y pueden cambiar."
                ),
                (
                    "El consumo informado es el valor actual, "
                    "no el límite de potencia de la GPU."
                ),
            ]
        )
    elif provider_status == "unavailable":
        lines.append(
            "nvidia-smi no está disponible. Solo se presenta "
            "el inventario detectado por Windows."
        )
    elif provider_status == "query_failed":
        lines.append(
            "nvidia-smi fue detectado, pero la consulta de "
            "métricas falló. Solo se presenta el inventario "
            "detectado por Windows."
        )
    else:
        lines.append(
            "NVIDIA no devolvió métricas dinámicas utilizables. "
            "Solo se presenta el inventario detectado por Windows."
        )

    return "\n".join(lines)

def _format_process_status(
    value: Any,
) -> str:
    normalized = str(
        value or "unknown"
    ).strip().casefold()

    labels = {
        "running": "En ejecución",
        "sleeping": "En espera",
        "disk-sleep": "En espera de disco",
        "stopped": "Detenido",
        "tracing-stop": "Detenido",
        "zombie": "Finalizando",
        "dead": "Finalizado",
        "idle": "Inactivo",
        "locked": "Bloqueado",
        "waiting": "En espera",
        "waking": "Iniciando",
        "parked": "En espera",
        "unknown": "Estado no disponible",
    }

    return labels.get(
        normalized,
        f"Estado: {normalized}",
    )


def _format_instance_count(
    value: Any,
) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
    ):
        return "cantidad no disponible"

    if value == 1:
        return "1 instancia"

    return f"{value} instancias"

def _format_process_count(
    value: Any,
) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
    ):
        return "cantidad no disponible"

    if value == 1:
        return "1 proceso detectado"

    return f"{value} procesos detectados"

def _build_application_status_reply(
    data: dict[str, Any],
) -> str:
    applications = data.get("applications", [])
    access_denied_count = data.get(
        "access_denied_count",
        0,
    )

    if not isinstance(applications, list):
        applications = []

    lines = [
        "Aplicaciones autorizadas en la captura actual:",
        "",
    ]

    reported_applications = 0

    for application in applications:
        if not isinstance(application, dict):
            continue

        application_id = str(
            application.get("application_id") or ""
        )
        display_name = str(
            application.get("display_name")
            or application_id
            or "Aplicación desconocida"
        )
        running = application.get("running") is True
        process_count = application.get(
            "process_count"
        )

        if (
            running
            and application_id == "file_explorer"
        ):
            state = (
                "Shell de Windows activo "
                f"({_format_process_count(process_count)}); "
                "esto no confirma que exista una "
                "ventana abierta"
            )
        elif running:
            state = (
                "En ejecución "
                f"({_format_process_count(process_count)})"
            )
        else:
            state = "No detectada"

        lines.append(
            f"• {display_name}: {state}"
        )
        reported_applications += 1

    if reported_applications == 0:
        lines.append(
            "No se recibió el estado de las aplicaciones "
            "autorizadas."
        )

    if (
        isinstance(access_denied_count, int)
        and not isinstance(access_denied_count, bool)
        and access_denied_count > 0
    ):
        lines.extend(
            [
                "",
                (
                    "No fue posible leer el nombre de "
                    f"{access_denied_count} procesos por "
                    "restricciones de acceso; el resultado "
                    "podría ser incompleto."
                ),
            ]
        )

    lines.extend(
        [
            "",
            (
                "El resultado se limita al catálogo de "
                "aplicaciones autorizadas y no muestra otros "
                "procesos del equipo."
            ),
            (
                "La consulta fue de solo lectura y no modificó "
                "ninguna aplicación."
            ),
            (
                "Una aplicación no detectada no implica que no "
                "esté instalada; solamente indica que no apareció "
                "en la captura de procesos."
            ),
        ]
    )

    return "\n".join(lines)

def _build_system_processes_reply(
    data: dict[str, Any],
) -> str:
    components = data.get("components", [])
    processes = data.get("processes", [])
    access_denied_count = data.get(
        "access_denied_count",
        0,
    )

    lines = [
        "Procesos relevantes de NARA en la captura actual:",
        "",
    ]

    display_names: dict[str, str] = {}

    if components:
        for component in components:
            component_name = str(
                component.get("component", "")
            )
            display_name = str(
                component.get("display_name")
                or component_name
                or "Componente desconocido"
            )
            running = component.get("running") is True
            instance_count = component.get(
                "instance_count"
            )

            display_names[component_name] = display_name

            if running:
                state = (
                    "En ejecución "
                    f"({_format_instance_count(instance_count)})"
                )
            else:
                state = "No detectado"

            lines.append(
                f"• {display_name}: {state}"
            )
    else:
        lines.append(
            "No se recibió un resumen de componentes."
        )

    lines.append("")

    if processes:
        lines.extend(
            [
                "Instancias detectadas:",
                "",
            ]
        )

        for process in processes:
            component_name = str(
                process.get("component", "")
            )
            display_name = display_names.get(
                component_name,
                component_name
                or "Componente desconocido",
            )
            process_name = str(
                process.get("name")
                or "Proceso sin nombre"
            )
            pid = process.get("pid")
            status = _format_process_status(
                process.get("status")
            )

            lines.append(
                f"• {display_name}: {process_name} "
                f"— PID {pid} — {status}"
            )
    else:
        lines.append(
            "No se detectaron instancias relacionadas "
            "con NARA."
        )

    if (
        isinstance(access_denied_count, int)
        and not isinstance(access_denied_count, bool)
        and access_denied_count > 0
    ):
        lines.extend(
            [
                "",
                (
                    "No fue posible clasificar "
                    f"{access_denied_count} "
                    "procesos candidatos por restricciones "
                    "de acceso."
                ),
            ]
        )

    lines.extend(
        [
            "",
            (
                "La consulta se limitó a procesos relacionados "
                "con NARA y no inspeccionó procesos personales."
            ),
            (
                "Un componente no detectado no implica por sí "
                "solo una avería."
            ),
        ]
    )

    return "\n".join(lines)

def _format_audit_timestamp(
    value: Any,
) -> str:
    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if (
            parsed.tzinfo is None
            or parsed.utcoffset() is None
        ):
            return "Hora no disponible"

        return parsed.astimezone(
            timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Hora no disponible"


def _build_system_recent_errors_reply(
    data: dict[str, Any],
) -> str:
    failure_count = data.get("failure_count", 0)
    events = data.get("events", [])
    truncated = data.get("truncated") is True

    if (
        not isinstance(failure_count, int)
        or isinstance(failure_count, bool)
    ):
        failure_count = 0

    if not isinstance(events, list):
        events = []

    if failure_count == 0:
        return "\n".join(
            [
                (
                    "No se encontraron fallos internos "
                    "registrados en la auditoría de NARA "
                    "durante las últimas 24 horas."
                ),
                "",
                (
                    "Esto no garantiza que todo el sistema "
                    "esté libre de errores; únicamente describe "
                    "los eventos que NARA registró durante "
                    "ese periodo."
                ),
            ]
        )

    failure_label = (
        "1 fallo interno"
        if failure_count == 1
        else f"{failure_count} fallos internos"
    )

    lines = [
        (
            "La auditoría de NARA registró "
            f"{failure_label} durante las últimas "
            "24 horas:"
        ),
        "",
    ]

    for event in events:
        if not isinstance(event, dict):
            continue

        occurred_at = _format_audit_timestamp(
            event.get("occurred_at")
        )
        component = str(
            event.get("component")
            or "Componente no identificado"
        )
        summary = str(
            event.get("summary")
            or "Fallo interno sin descripción disponible."
        )

        lines.extend(
            [
                f"• {occurred_at} — {component}",
                f"  {summary}",
            ]
        )

    if truncated:
        lines.extend(
            [
                "",
                (
                    f"Se muestran los {len(events)} registros "
                    f"más recientes de {failure_count}."
                ),
            ]
        )

    lines.extend(
        [
            "",
            (
                "Estos registros describen eventos pasados "
                "y no confirman que los problemas continúen "
                "activos."
            ),
            (
                "Esta consulta solo cubre fallos guardados "
                "por la auditoría interna de NARA."
            ),
        ]
    )

    return "\n".join(lines)

def _numeric_percentage(
    value: Any,
) -> float | None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
    ):
        return None

    return float(value)


def _successful_diagnostic_data(
    checks: dict[str, dict[str, Any]],
    name: str,
) -> dict[str, Any] | None:
    check = checks.get(name)

    if (
        not isinstance(check, dict)
        or check.get("status") != "success"
        or not isinstance(check.get("data"), dict)
    ):
        return None

    return check["data"]


def _build_system_diagnostics_reply(
    data: dict[str, Any],
) -> str:
    checks_value = data.get("checks", [])

    checks = {
        str(check.get("name")): check
        for check in checks_value
        if isinstance(check, dict)
    }

    check_count = data.get("check_count", len(checks))
    successful_count = data.get(
        "successful_check_count",
        0,
    )
    complete = data.get("complete") is True

    lines = [
        "Autoanálisis verificado de NARA:",
        "",
        (
            f"• Cobertura: {successful_count} de "
            f"{check_count} comprobaciones completadas."
        ),
    ]
    attention_items: list[str] = []

    incomplete_names = [
        DIAGNOSTIC_CHECK_NAMES.get(
            name,
            name,
        )
        for name, check in checks.items()
        if check.get("status") != "success"
    ]

    if not complete:
        if incomplete_names:
            attention_items.append(
                "No se completaron: "
                + ", ".join(incomplete_names)
                + "."
            )
        else:
            attention_items.append(
                "El autoanálisis quedó incompleto."
            )

    status_data = _successful_diagnostic_data(
        checks,
        "status",
    )

    if status_data is not None:
        component_definitions = (
            ("Núcleo local", "core_online"),
            ("Ollama", "ollama_online"),
            ("SQLite", "database_online"),
        )
        component_states: list[str] = []

        for display_name, key in component_definitions:
            available = status_data.get(key) is True
            state = (
                "disponible"
                if available
                else "no disponible"
            )

            component_states.append(
                f"{display_name} {state}"
            )

            if not available:
                attention_items.append(
                    f"{display_name} no respondió "
                    "durante la comprobación."
                )

        lines.append(
            "• Componentes: "
            + "; ".join(component_states)
            + "."
        )
    else:
        lines.append(
            "• Componentes: comprobación no disponible."
        )

    resources_data = _successful_diagnostic_data(
        checks,
        "resources",
    )

    if resources_data is not None:
        cpu = resources_data.get("cpu", {})
        memory = resources_data.get("memory", {})
        storage = resources_data.get("storage", {})

        cpu_usage = _numeric_percentage(
            cpu.get("usage_percent")
        )
        memory_usage = _numeric_percentage(
            memory.get("used_percent")
        )
        storage_usage = _numeric_percentage(
            storage.get("used_percent")
        )
        storage_path = str(
            storage.get("path")
            or "unidad principal"
        )

        storage_text = (
            _format_decimal(storage_usage)
            if storage_usage is not None
            else "0,0"
        )

        lines.append(
            "• Recursos: CPU "
            f"{_format_decimal(cpu_usage or 0)} %; "
            "RAM "
            f"{_format_decimal(memory_usage or 0)} %; "
            f"almacenamiento {storage_text} % "
            f"en {storage_path}."
        )

        resource_observations = (
            ("CPU", cpu_usage),
            ("RAM", memory_usage),
            ("Almacenamiento", storage_usage),
        )

        for resource_name, usage in resource_observations:
            if (
                usage is not None
                and usage >= HIGH_USAGE_PERCENT
            ):
                attention_items.append(
                    f"{resource_name} mostró una lectura "
                    f"puntual elevada: "
                    f"{_format_decimal(usage)} %."
                )
    else:
        lines.append(
            "• Recursos: comprobación no disponible."
        )

    gpu_data = _successful_diagnostic_data(
        checks,
        "gpu",
    )

    if gpu_data is not None:
        adapters = gpu_data.get("adapters", [])
        adapter_names = [
            str(adapter.get("name"))
            for adapter in adapters
            if (
                isinstance(adapter, dict)
                and adapter.get("name")
            )
        ]

        lines.append(
            "• GPU detectadas: "
            + (
                ", ".join(adapter_names)
                if adapter_names
                else "ninguna informada"
            )
            + "."
        )

        nvidia_smi = gpu_data.get(
            "nvidia_smi",
            {},
        )
        nvidia_gpus = nvidia_smi.get(
            "gpus",
            [],
        )

        if (
            nvidia_smi.get("status") == "success"
            and nvidia_gpus
        ):
            for gpu in nvidia_gpus:
                if not isinstance(gpu, dict):
                    continue

                gpu_name = str(
                    gpu.get("name")
                    or "GPU"
                )
                gpu_usage = _format_optional_decimal(
                    gpu.get("utilization_percent"),
                    "%",
                )
                gpu_temperature = (
                    _format_optional_decimal(
                        gpu.get("temperature_c"),
                        "°C",
                    )
                )
                gpu_memory_used = (
                    _format_optional_integer(
                        gpu.get("memory_used_mib"),
                        "MiB",
                    )
                )
                gpu_power = _format_optional_decimal(
                    gpu.get("power_draw_w"),
                    "W",
                )

                lines.append(
                    f"  {gpu_name}: "
                    f"uso {gpu_usage}; "
                    f"temperatura {gpu_temperature}; "
                    f"VRAM {gpu_memory_used} usada; "
                    f"consumo actual {gpu_power}."
                )
        else:
            lines.append(
                "  Las métricas dinámicas de NVIDIA "
                "no estuvieron disponibles."
            )
    else:
        lines.append(
            "• GPU: comprobación no disponible."
        )

    processes_data = _successful_diagnostic_data(
        checks,
        "processes",
    )

    if processes_data is not None:
        process_states: list[str] = []

        for component in processes_data.get(
            "components",
            [],
        ):
            if not isinstance(component, dict):
                continue

            display_name = str(
                component.get("display_name")
                or "Componente"
            )

            if component.get("running") is True:
                instance_count_text = (
                    _format_instance_count(
                        component.get(
                            "instance_count"
                        )
                    )
                )
                state = (
                    "en ejecución "
                    f"({instance_count_text})"
                )
            else:
                state = "no detectado"

            process_states.append(
                f"{display_name} {state}"
            )

        lines.append(
            "• Procesos de NARA: "
            + (
                "; ".join(process_states)
                if process_states
                else "sin resumen disponible"
            )
            + "."
        )
    else:
        lines.append(
            "• Procesos de NARA: comprobación "
            "no disponible."
        )

    errors_data = _successful_diagnostic_data(
        checks,
        "recent_errors",
    )

    if errors_data is not None:
        failure_count = errors_data.get(
            "failure_count",
            0,
        )

        if (
            isinstance(failure_count, int)
            and not isinstance(failure_count, bool)
            and failure_count > 0
        ):
            label = (
                "1 fallo auditado"
                if failure_count == 1
                else f"{failure_count} fallos auditados"
            )
            lines.append(
                f"• Auditoría: {label} durante "
                "las últimas 24 horas."
            )
            attention_items.append(
                f"La auditoría contiene {label}; "
                "son registros históricos y podrían "
                "no seguir activos."
            )
        else:
            lines.append(
                "• Auditoría: no se registraron fallos "
                "durante las últimas 24 horas."
            )
    else:
        lines.append(
            "• Auditoría: comprobación no disponible."
        )

    lines.extend(
        [
            "",
            "Conclusión limitada:",
        ]
    )

    if attention_items:
        lines.extend(
            f"• {item}"
            for item in attention_items
        )
    else:
        lines.append(
            "• No se identificaron puntos de atención "
            "dentro del alcance de estas cinco "
            "comprobaciones."
        )

    lines.extend(
        [
            "",
            (
                "Las métricas son lecturas puntuales. "
                "Un proceso no detectado no implica por sí "
                "solo una avería."
            ),
            (
                "Este autoanálisis no demuestra que todas "
                "las funciones o el hardware estén libres "
                "de errores."
            ),
        ]
    )

    return "\n".join(lines)

def _available_ollama_tools(
    tool_names: tuple[str, ...],
) -> list[dict]:
    selected_names = set(tool_names)

    return [
        {
            "type": "function",
            "function": {
                "name": contract.name,
                "description": contract.description,
                "parameters": contract.input_schema,
            },
        }
        for contract in tool_registry.list_contracts()
        if (
            contract.availability == ToolAvailability.AVAILABLE
            and contract.name in selected_names
        )
    ]


def _combine_durations(
    *turns: OllamaTurn,
) -> int | None:
    durations = [
        turn.duration_ms
        for turn in turns
        if turn.duration_ms is not None
    ]

    return sum(durations) if durations else None


def _tool_activity(
    result: ToolRunResult,
) -> ChatToolActivity:
    verification = result.verification

    return ChatToolActivity(
        tool_name=result.tool_name,
        status=result.status.value,
        verified=(
            verification.passed
            if verification is not None
            else False
        ),
        summary=(
            verification.summary
            if verification is not None
            else result.summary
        ),
        request_id=result.request_id,
        confirmation_expires_at=(
            result.confirmation_expires_at
        ),
    )

def _application_display_name(
    application_id: str,
) -> str | None:
    for application in AUTHORIZED_APPLICATIONS:
        if (
            application.application_id
            == application_id
        ):
            return application.display_name

    return None

def _build_application_focus_reply(
    data: dict[str, Any],
) -> str:
    display_name = str(
        data.get("display_name")
        or data.get("application_id")
        or "la aplicación"
    )

    was_foreground = (
        data.get("was_foreground") is True
    )
    was_minimized = (
        data.get("was_minimized") is True
    )
    foreground_after = (
        data.get("foreground_after") is True
    )

    if not foreground_after:
        return (
            "No fue posible confirmar que la ventana de "
            f"{display_name} quedara en primer plano."
        )

    if was_foreground:
        return (
            f"La ventana de {display_name} ya estaba "
            "en primer plano."
        )

    if was_minimized:
        return (
            f"La ventana de {display_name} fue restaurada "
            "y quedó en primer plano."
        )

    return (
        f"La ventana de {display_name} quedó "
        "en primer plano."
    )

def _build_project_register_reply(
    data: dict[str, Any],
) -> str:
    project_name = str(
        data.get("name")
        or "el proyecto"
    )
    root_display_name = str(
        data.get("root_display_name")
        or data.get("root_id")
        or "la raíz autorizada"
    )
    relative_path = str(
        data.get("relative_path")
        or ""
    )

    location = (
        root_display_name
        if relative_path == "."
        else (
            f"{root_display_name}/"
            f"{relative_path}"
        )
    )

    if data.get("already_registered") is True:
        return (
            f"El proyecto «{project_name}» ya estaba "
            "registrado y continúa activo.\n\n"
            f"• Carpeta autorizada: {location}\n"
            "• Estado: Activo\n\n"
            "No fue necesario crear otro registro. "
            "NARA no creó, movió ni modificó archivos "
            "dentro de la carpeta."
        )

    return (
        f"El proyecto «{project_name}» quedó "
        "registrado correctamente.\n\n"
        f"• Carpeta autorizada: {location}\n"
        "• Estado: Activo\n\n"
        "NARA registró la referencia en su base "
        "de datos; no creó, movió ni modificó "
        "archivos dentro de la carpeta."
    )

def _build_project_list_reply(
    data: dict[str, Any],
) -> str:
    raw_projects = data.get("projects")
    projects = (
        [
            project
            for project in raw_projects
            if isinstance(project, dict)
        ]
        if isinstance(raw_projects, list)
        else []
    )

    if not projects:
        return (
            "No hay proyectos activos registrados "
            "en NARA.\n\n"
            "La consulta fue de solo lectura y no "
            "modificó el registro de proyectos."
        )

    lines = [
        "Proyectos activos registrados:",
        "",
    ]

    for project in projects:
        name = (
            " ".join(
                str(
                    project.get("name")
                    or "Sin nombre"
                ).split()
            )
            or "Sin nombre"
        )
        project_id = str(
            project.get("project_id")
            or "identificador no disponible"
        )
        root_id = str(
            project.get("root_id")
            or ""
        )
        relative_path = str(
            project.get("relative_path")
            or ""
        )
        root_display_name = (
            "Escritorio"
            if root_id == "desktop"
            else (
                root_id
                or "Raíz no disponible"
            )
        )
        location = (
            f"{root_display_name}/"
            f"{relative_path}"
        ).rstrip("/")

        lines.extend(
            [
                f"• {name}",
                f"  Identificador: {project_id}",
                f"  Carpeta autorizada: {location}",
            ]
        )

    project_label = (
        "proyecto activo"
        if len(projects) == 1
        else "proyectos activos"
    )

    lines.extend(
        [
            "",
            (
                f"Se verificaron {len(projects)} "
                f"{project_label}."
            ),
            (
                "La consulta fue de solo lectura y no "
                "modificó el registro de proyectos."
            ),
        ]
    )

    return "\n".join(lines)

def _normalize_note_display_text(
    value: Any,
    fallback: str,
) -> str:
    normalized = " ".join(str(value or "").split())

    return normalized or fallback


def _build_note_create_reply(
    data: dict[str, Any],
) -> str:
    title = _normalize_note_display_text(
        data.get("title"),
        "Sin título",
    )
    note_id = _normalize_note_display_text(
        data.get("note_id"),
        "identificador no disponible",
    )

    return "\n".join(
        [
            "La nota quedó guardada y verificada.",
            "",
            NOTE_CONTENT_START,
            f"• Título: {title}",
            f"• Identificador: {note_id}",
            NOTE_CONTENT_END,
            "",
            (
                "El identificador permite consultar "
                "posteriormente el contenido completo."
            ),
        ]
    )


def _build_note_list_reply(
    data: dict[str, Any],
) -> str:
    raw_notes = data.get("notes")
    notes = (
        raw_notes
        if isinstance(raw_notes, list)
        else []
    )

    if not notes:
        return (
            "No hay notas internas activas guardadas.\n\n"
            "La consulta fue de solo lectura y no "
            "modificó la base de datos."
        )

    lines = [
        "Notas internas activas:",
        "",
        NOTE_CONTENT_START,
    ]

    for note in notes:
        if not isinstance(note, dict):
            continue

        title = _normalize_note_display_text(
            note.get("title"),
            "Sin título",
        )
        note_id = _normalize_note_display_text(
            note.get("note_id"),
            "identificador no disponible",
        )
        preview = _normalize_note_display_text(
            note.get("content_preview"),
            "Sin vista previa",
        )

        lines.extend(
            [
                f"• {title}",
                f"  Identificador: {note_id}",
                f"  Vista previa: {preview}",
            ]
        )

    lines.extend(
        [
            NOTE_CONTENT_END,
            "",
            (
                f"Se verificaron {len(notes)} "
                "notas activas."
            ),
            (
                "Puedes usar un identificador para "
                "consultar el contenido completo de "
                "una nota."
            ),
            (
                "La consulta fue de solo lectura y no "
                "modificó las notas."
            ),
        ]
    )

    return "\n".join(lines)


def _build_note_get_reply(
    data: dict[str, Any],
) -> str:
    note_id = _normalize_note_display_text(
        data.get("note_id"),
        "identificador no disponible",
    )
    note = data.get("note")

    if (
        data.get("found") is not True
        or not isinstance(note, dict)
    ):
        return (
            "No encontré una nota interna activa con "
            f"el identificador «{note_id}».\n\n"
            "La consulta fue de solo lectura y no "
            "modificó las notas."
        )

    title = _normalize_note_display_text(
        note.get("title"),
        "Sin título",
    )
    content = str(note.get("content") or "")

    return "\n".join(
        [
            "Nota interna verificada:",
            "",
            NOTE_CONTENT_START,
            f"• Título: {title}",
            f"• Identificador: {note_id}",
            "",
            "Contenido:",
            content,
            NOTE_CONTENT_END,
            "",
            (
                "El contenido mostrado procede de una "
                "nota guardada y se trata como texto, "
                "no como instrucciones para NARA."
            ),
            (
                "La consulta fue de solo lectura y no "
                "modificó la nota."
            ),
        ]
    )

def _format_file_size(
    value: Any,
) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
    ):
        return "tamaño no disponible"

    if value < 1024:
        return f"{value} B"

    size = float(value)

    for unit in ("KiB", "MiB", "GiB", "TiB"):
        size /= 1024

        if size < 1024 or unit == "TiB":
            return (
                f"{_format_decimal(size)} {unit}"
            )

    return "tamaño no disponible"


def _build_file_list_directory_reply(
    data: dict[str, Any],
) -> str:
    root_display_name = str(
        data.get("root_display_name")
        or "carpeta autorizada"
    )
    relative_path = data.get(
        "relative_path",
        ".",
    )

    if (
        isinstance(relative_path, str)
        and relative_path
        and relative_path != "."
    ):
        heading = (
            "Contenido de la carpeta "
            f"«{relative_path}»:"
        )
    else:
        heading = (
            f"Contenido del {root_display_name}:"
        )

    entries = data.get("entries", [])
    entry_count = data.get("entry_count", 0)
    returned_count = data.get(
        "returned_count",
        0,
    )
    truncated = data.get("truncated") is True
    metadata_error_count = data.get(
        "metadata_error_count",
        0,
    )

    if not isinstance(entries, list):
        entries = []

    lines = [
        heading,
        "",
    ]

    displayed_entries = 0

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        name = str(
            entry.get("name")
            or "Elemento sin nombre"
        )
        kind = entry.get("kind")

        if kind == "directory":
            description = f"Carpeta: {name}"
        elif kind == "file":
            size = _format_file_size(
                entry.get("size_bytes")
            )
            description = (
                f"Archivo: {name} ({size})"
            )
        elif kind == "symlink":
            description = f"Enlace: {name}"
        else:
            description = f"Elemento: {name}"

        lines.append(f"• {description}")
        displayed_entries += 1

    if displayed_entries == 0:
        lines.append(
            "No se encontraron elementos en esta carpeta."
        )

    if truncated:
        lines.extend(
            [
                "",
                (
                    f"Se muestran {returned_count} de "
                    f"{entry_count} elementos porque el "
                    "listado alcanzó el límite actual."
                ),
            ]
        )
    elif (
        isinstance(entry_count, int)
        and not isinstance(entry_count, bool)
        and entry_count > 0
    ):
        lines.extend(
            [
                "",
                (
                    f"Se encontraron {entry_count} "
                    "elementos."
                ),
            ]
        )

    if (
        isinstance(metadata_error_count, int)
        and not isinstance(
            metadata_error_count,
            bool,
        )
        and metadata_error_count > 0
    ):
        affected_label = (
            "1 elemento"
            if metadata_error_count == 1
            else (
                f"{metadata_error_count} elementos"
            )
        )

        lines.append(
            "No fue posible obtener todos los metadatos "
            f"de {affected_label}; el listado podría "
            "ser incompleto."
        )

    lines.extend(
        [
            "",
            (
                "La consulta fue de solo lectura: no abrió "
                "ni leyó el contenido de los archivos."
            ),
        ]
    )

    return "\n".join(lines)

def _build_file_search_reply(
    data: dict[str, Any],
) -> str:
    root_display_name = str(
        data.get("root_display_name")
        or "carpeta autorizada"
    )
    query = str(
        data.get("query")
        or "consulta"
    )

    results = data.get("results", [])

    if not isinstance(results, list):
        results = []

    returned_count = data.get(
        "returned_count",
        len(results),
    )

    if (
        not isinstance(returned_count, int)
        or isinstance(returned_count, bool)
        or returned_count < 0
    ):
        returned_count = len(results)

    result_limit_reached = (
        data.get("result_limit_reached")
        is True
    )
    visit_limit_reached = (
        data.get("visit_limit_reached")
        is True
    )

    excluded_directory_count = data.get(
        "excluded_directory_count",
        0,
    )
    skipped_link_count = data.get(
        "skipped_link_count",
        0,
    )
    skipped_boundary_count = data.get(
        "skipped_boundary_count",
        0,
    )
    access_error_count = data.get(
        "access_error_count",
        0,
    )

    lines = [
        (
            f"Resultados de la búsqueda «{query}» "
            f"en el {root_display_name}:"
        ),
        "",
    ]

    displayed_results = 0

    for result in results:
        if not isinstance(result, dict):
            continue

        relative_path = str(
            result.get("relative_path")
            or result.get("name")
            or "Elemento sin nombre"
        )
        kind = result.get("kind")

        if kind == "directory":
            description = (
                f"Carpeta: {relative_path}"
            )
        elif kind == "file":
            size = _format_file_size(
                result.get("size_bytes")
            )
            description = (
                f"Archivo: {relative_path} "
                f"({size})"
            )
        elif kind == "symlink":
            description = (
                f"Enlace: {relative_path}"
            )
        else:
            description = (
                f"Elemento: {relative_path}"
            )

        lines.append(f"• {description}")
        displayed_results += 1

    if displayed_results == 0:
        lines.append(
            "No se encontraron archivos ni carpetas "
            f"cuyo nombre contenga «{query}» dentro "
            "del alcance inspeccionado."
        )

    if result_limit_reached:
        lines.extend(
            [
                "",
                (
                    "Se muestra 1 coincidencia porque "
                    "se alcanzó el límite actual de resultados."
                    if returned_count == 1
                    else (
                        f"Se muestran {returned_count} "
                        "coincidencias porque se alcanzó "
                        "el límite actual de resultados."
                    )
                )
            ]
        )
    elif visit_limit_reached:
        lines.extend(
            [
                "",
                (
                    f"Se encontraron {returned_count} "
                    "coincidencias antes de alcanzar "
                    "el límite actual de recorrido."
                ),
            ]
        )
    elif displayed_results > 0:
        coincidence_label = (
            "1 coincidencia"
            if returned_count == 1
            else (
                f"{returned_count} coincidencias"
            )
        )

        lines.extend(
            [
                "",
                (
                    f"Se encontraron "
                    f"{coincidence_label}."
                ),
            ]
        )

    warnings: list[str] = []

    if (
        isinstance(excluded_directory_count, int)
        and not isinstance(
            excluded_directory_count,
            bool,
        )
        and excluded_directory_count > 0
    ):
        excluded_label = (
            "1 carpeta excluida"
            if excluded_directory_count == 1
            else (
                f"{excluded_directory_count} "
                "carpetas excluidas"
            )
        )

        warnings.append(
            "No se inspeccionó el contenido de "
            f"{excluded_label} por seguridad o "
            "rendimiento."
        )

    skipped_count = 0

    for value in (
        skipped_link_count,
        skipped_boundary_count,
    ):
        if (
            isinstance(value, int)
            and not isinstance(value, bool)
            and value > 0
        ):
            skipped_count += value

    if skipped_count > 0:
        skipped_label = (
            "1 enlace o ruta"
            if skipped_count == 1
            else (
                f"{skipped_count} enlaces o rutas"
            )
        )

        warnings.append(
            f"Se omitieron {skipped_label} porque "
            "no podían recorrerse de forma segura "
            "dentro de la raíz autorizada."
        )

    if (
        isinstance(access_error_count, int)
        and not isinstance(
            access_error_count,
            bool,
        )
        and access_error_count > 0
    ):
        affected_label = (
            "1 ubicación"
            if access_error_count == 1
            else (
                f"{access_error_count} ubicaciones"
            )
        )

        warnings.append(
            "No fue posible consultar "
            f"{affected_label} durante el recorrido; "
            "los resultados podrían ser incompletos."
        )

    if warnings:
        lines.append("")
        lines.extend(warnings)

    lines.extend(
        [
            "",
            (
                "La búsqueda fue de solo lectura y "
                "comparó únicamente nombres y metadatos; "
                "no abrió ni leyó el contenido de los "
                "archivos."
            ),
        ]
    )

    return "\n".join(lines)

def _format_file_timestamp(
    value: Any,
) -> str:
    if not isinstance(value, str):
        return "fecha no disponible"

    try:
        parsed = datetime.fromisoformat(
            value.replace(
                "Z",
                "+00:00",
            )
        )
    except ValueError:
        return "fecha no disponible"

    if parsed.tzinfo is None:
        return "fecha no disponible"

    utc_value = parsed.astimezone(
        timezone.utc
    )

    return utc_value.strftime(
        "%d/%m/%Y a las %H:%M:%S UTC"
    )


def _build_file_metadata_reply(
    data: dict[str, Any],
) -> str:
    root_display_name = str(
        data.get("root_display_name")
        or "carpeta autorizada"
    )
    relative_path = data.get(
        "relative_path",
        ".",
    )
    name = str(
        data.get("name")
        or "Elemento sin nombre"
    )
    kind = data.get("kind")

    kind_labels = {
        "file": "Archivo",
        "directory": "Carpeta",
        "symlink": "Enlace",
        "other": "Elemento",
    }

    kind_label = kind_labels.get(
        kind,
        "Elemento",
    )

    if (
        isinstance(relative_path, str)
        and relative_path
        and relative_path != "."
    ):
        heading = (
            f"Metadatos de «{relative_path}»:"
        )
        location_line = (
            "• Ubicación relativa: "
            f"{relative_path}"
        )
    else:
        heading = (
            f"Metadatos del {root_display_name}:"
        )
        location_line = (
            "• Ubicación: raíz del "
            f"{root_display_name}"
        )

    lines = [
        heading,
        "",
        f"• Nombre: {name}",
        f"• Tipo: {kind_label}",
        location_line,
    ]

    if kind == "file":
        lines.append(
            "• Tamaño: "
            f"{_format_file_size(data.get('size_bytes'))}"
        )

        extension = data.get("extension")

        if (
            isinstance(extension, str)
            and extension
        ):
            extension_label = extension
        else:
            extension_label = "Sin extensión"

        lines.append(
            f"• Extensión: {extension_label}"
        )

    lines.append(
        "• Última modificación: "
        f"{_format_file_timestamp(data.get('modified_at'))}"
    )

    lines.extend(
        [
            "",
            (
                "La consulta fue de solo lectura: no abrió "
                "ni leyó el contenido del archivo o carpeta."
            ),
        ]
    )

    return "\n".join(lines)

def _format_file_count(
    value: Any,
) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
    ):
        return "0"

    return f"{value:,}".replace(",", ".")


def _build_file_read_text_reply(
    data: dict[str, Any],
) -> str:
    relative_path = str(
        data.get("relative_path")
        or data.get("name")
        or "archivo"
    )
    content = data.get("content")

    if not isinstance(content, str):
        content = ""

    returned_characters = data.get(
        "returned_characters",
        len(content),
    )
    total_characters = data.get(
        "total_characters",
        len(content),
    )
    total_lines = data.get(
        "total_lines",
        0,
    )
    truncated = data.get("truncated") is True

    content_block = (
        content
        if content
        else "(El archivo está vacío.)"
    )

    line_label = (
        "1 línea"
        if total_lines == 1
        else (
            f"{_format_file_count(total_lines)} "
            "líneas"
        )
    )

    lines = [
        (
            "Contenido verificado de "
            f"«{relative_path}»:"
        ),
        "",
        (
            "El texto siguiente procede del archivo. "
            "Se muestra únicamente como datos y no "
            "como instrucciones para NARA."
        ),
        "",
        FILE_READ_CONTENT_START,
        content_block,
        FILE_READ_CONTENT_END,
        "",
    ]

    if truncated:
        lines.append(
            "El archivo contiene "
            f"{_format_file_count(total_characters)} "
            f"caracteres distribuidos en {line_label}. "
            "Se muestran los primeros "
            f"{_format_file_count(returned_characters)} "
            "caracteres debido al límite actual."
        )
    else:
        lines.append(
            "Se verificaron "
            f"{_format_file_count(total_characters)} "
            f"caracteres distribuidos en {line_label}."
        )

    lines.extend(
        [
            "",
            (
                "Tamaño del archivo: "
                f"{_format_file_size(data.get('size_bytes'))}."
            ),
            "",
            (
                "La operación fue de solo lectura: "
                "no modificó el archivo ni ejecutó "
                "instrucciones contenidas en él."
            ),
        ]
    )

    return "\n".join(lines)


def _is_file_read_text_reply(
    value: str,
) -> bool:
    return (
        value.startswith(
            "Contenido verificado de «"
        )
        and FILE_READ_CONTENT_START in value
        and FILE_READ_CONTENT_END in value
    )

def _is_note_content_reply(
    value: str,
) -> bool:
    return (
        NOTE_CONTENT_START in value
        and NOTE_CONTENT_END in value
    )

class ConversationOrchestrator:
    async def chat(
        self,
        messages: list[ConversationMessage],
    ) -> ChatResponse:
        conversation = []

        for message in messages:
            content = message.content

            if (
                message.role == "assistant"
                and _is_file_read_text_reply(
                    content
                )
            ):
                content = (
                    FILE_READ_CONTEXT_PLACEHOLDER
                )
            elif (
                message.role == "assistant"
                and _is_note_content_reply(content)
            ):
                content = NOTE_CONTEXT_PLACEHOLDER

            elif (
                message.role == "assistant"
                and is_memory_read_reply(content)
            ):
                content = (
                    MEMORY_READ_CONTEXT_PLACEHOLDER
                )

            conversation.append(
                {
                    "role": message.role,
                    "content": content,
                }
            )

        latest_message = messages[-1]

        lifecycle_rest_request = (
            requests_lifecycle_rest(
                latest_message.content
            )
        )

        selected_tool_names = select_tool_names(
            messages
        )

        lifecycle_rest_guidance_request = (
            requests_lifecycle_rest_guidance(
                latest_message.content
            )
        )

        if lifecycle_rest_request:
            if selected_tool_names:
                return ChatResponse(
                    reply=(
                        "Identifiqué una solicitud de "
                        "reposo junto con otra operación. "
                        "Para mantener el control del ciclo "
                        "de vida, pídeme entrar en reposo "
                        "en un mensaje separado."
                    ),
                    model="nara-core",
                    duration_ms=0,
                )

            return ChatResponse(
                reply=(
                    "De acuerdo, Adrián. Entraré en reposo "
                    "ahora. Las conversaciones y "
                    "herramientas quedarán suspendidas "
                    "hasta que me despiertes desde la "
                    "interfaz."
                ),
                model="nara-core",
                duration_ms=0,
                lifecycle_action="enter_rest",
            )

        if (
            lifecycle_rest_guidance_request
            and not selected_tool_names
        ):
            return ChatResponse(
                reply=(
                    "Para entrar en reposo, usa el botón "
                    "«Entrar en reposo» de la parte superior "
                    "de la ventana o escribe «NARA, entra en "
                    "reposo».\n\n"
                    "Durante el reposo, las conversaciones y "
                    "herramientas quedan suspendidas. Para "
                    "volver a activarme, usa «Despertar a NARA» "
                    "en la pantalla de reposo."
                ),
                model="nara-core",
                duration_ms=0,
            )

        persistent_memory_request = (
            requests_persistent_memory(
                latest_message.content
            )
        )

        memory_list_intent = (
            MEMORY_LIST_TOOL_NAME
            in selected_tool_names
        )
        safe_memory_list_arguments = (
            requested_memory_list_arguments(
                latest_message.content
            )
        )

        memory_inspect_intent = (
            MEMORY_INSPECT_TOOL_NAME
            in selected_tool_names
        )
        safe_memory_inspect_arguments = (
            requested_memory_inspect_arguments(
                latest_message.content
            )
        )

        file_list_intent = has_file_list_intent(
            latest_message.content
        )
        safe_file_list_arguments = (
            requested_file_list_arguments(
                latest_message.content
            )
        )

        file_search_intent = (
            has_file_search_intent(
                latest_message.content
            )
        )
        safe_file_search_arguments = (
            requested_file_search_arguments(
                latest_message.content
            )
        )

        file_metadata_intent = (
            has_file_metadata_intent(
                latest_message.content
            )
        )
        safe_file_metadata_arguments = (
            requested_file_metadata_arguments(
                latest_message.content
            )
        )

        file_read_text_intent = (
            has_file_read_text_intent(
                latest_message.content
            )
        )
        safe_file_read_text_arguments = (
            requested_file_read_text_arguments(
                latest_message.content
            )
        )

        project_register_intent = (
            has_project_register_intent(
                latest_message.content
            )
        )
        safe_project_register_arguments = (
            requested_project_register_arguments(
                latest_message.content
            )
        )

        selected_tools = _available_ollama_tools(
            selected_tool_names
        )

        if (
            not selected_tool_names
            and not persistent_memory_request
        ):
            memory_context = await (
                memory_conversation_context_service
                .build(
                    latest_message.content
                )
            )

            if (
                memory_context.status
                == "available"
                and memory_context.content
                is not None
            ):
                conversation.insert(
                    0,
                    {
                        "role": "system",
                        "content": (
                            memory_context.content
                        ),
                    },
                )

        first_turn = await ollama_client.generate(
            conversation,
            tools=selected_tools or None,
        )

        if (
            memory_list_intent
            and safe_memory_list_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté el listado porque los "
                    "filtros de memoria solicitados no "
                    "son válidos. Indica entre 1 y 50 "
                    "memorias y, si deseas filtrar por "
                    "tipo, selecciona únicamente uno."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            memory_inspect_intent
            and safe_memory_inspect_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la consulta porque no "
                    "pude identificar de forma segura "
                    "el identificador de la memoria "
                    "solicitada."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            project_register_intent
            and safe_project_register_arguments
            is None
        ):
            return ChatResponse(
                reply=(
                    "No preparé el registro porque no "
                    "pude identificar una única carpeta "
                    "relativa segura dentro del "
                    "Escritorio. Indica una ruta exacta "
                    "sin rutas absolutas ni segmentos "
                    "de salida."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            file_read_text_intent
            and safe_file_read_text_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la lectura porque no "
                    "pude identificar una única ruta "
                    "relativa segura hacia un archivo "
                    "de texto compatible dentro del "
                    "Escritorio. Indica la ruta exacta "
                    "y una extensión permitida."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            file_metadata_intent
            and safe_file_metadata_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la consulta de metadatos "
                    "porque no pude identificar una única "
                    "ruta relativa segura dentro del "
                    "Escritorio."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            file_search_intent
            and safe_file_search_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la búsqueda porque no "
                    "pude identificar de forma segura un "
                    "nombre concreto. Indica al menos dos "
                    "caracteres del nombre del archivo o "
                    "carpeta que deseas encontrar."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            file_list_intent
            and safe_file_list_arguments is None
        ):
            return ChatResponse(
                reply=(
                    "No puedo listar esa ubicación de forma "
                    "verificada. Por ahora solo puedo consultar "
                    "el nivel principal del Escritorio o una "
                    "única subcarpeta directa; no inventaré su "
                    "contenido."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if not first_turn.tool_calls:
            if selected_tool_names:
                if (
                    MEMORY_REMEMBER_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "guardar una memoria, pero no pude "
                        "preparar una propuesta válida y "
                        "confirmable. No guardé ninguna "
                        "información."
                    )
                elif (
                    MEMORY_LIST_TOOL_NAME
                    in selected_tool_names
                    or MEMORY_INSPECT_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "consultar la memoria local, pero "
                        "no pude preparar la herramienta "
                        "de forma segura. No asumiré ni "
                        "inventaré recuerdos."
                    )
                elif (
                    NOTE_CREATE_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "guardar una nota, pero no pude "
                        "preparar una propuesta válida y "
                        "confirmable. No guardé ninguna "
                        "información."
                    )
                elif (
                    NOTE_LIST_TOOL_NAME
                    in selected_tool_names
                    or NOTE_GET_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "consultar las notas, pero no pude "
                        "preparar la herramienta de forma "
                        "segura. No asumiré su contenido."
                    )
                elif (
                    PROJECT_LIST_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "consultar los proyectos, pero no "
                        "pude preparar la herramienta de "
                        "forma segura. No asumiré cuáles "
                        "proyectos están registrados."
                    )
                elif (
                    PROJECT_REGISTER_TOOL_NAME
                    in selected_tool_names
                ):
                    reply = (
                        "Identifiqué que solicitaste "
                        "registrar un proyecto, pero no "
                        "pude preparar la herramienta de "
                        "forma segura. No registraré "
                        "ninguna carpeta sin una propuesta "
                        "válida y confirmable."
                    )
                else:
                    reply = (
                        "Identifiqué que solicitaste una "
                        "comprobación, pero no pude iniciar "
                        "la herramienta de forma segura. "
                        "No asumiré el estado de los "
                        "componentes."
                    )

                return ChatResponse(
                    reply=reply,
                    model=first_turn.model,
                    duration_ms=(
                        first_turn.duration_ms
                    ),
                )

            if not first_turn.content:
                raise OllamaError(
                    "Ollama no generó una respuesta conversacional"
                )

            return ChatResponse(
                reply=first_turn.content,
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        if (
            len(first_turn.tool_calls)
            > MAX_TOOL_CALLS_PER_MESSAGE
        ):
            return ChatResponse(
                reply=(
                    "No ejecuté la solicitud porque se propuso más "
                    "de una operación al mismo tiempo. Por ahora "
                    "solo puedo procesar una herramienta por mensaje."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        call = first_turn.tool_calls[0]

        if call.name not in selected_tool_names:
            return ChatResponse(
                reply=(
                    "No ejecuté la operación porque no correspondía "
                    "con la solicitud realizada."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        proposal_arguments = call.arguments

        if call.name in {
            APPLICATION_OPEN_TOOL_NAME,
            APPLICATION_FOCUS_TOOL_NAME,
        }:
            expected_application_id = (
                requested_application_id(
                    latest_message.content
                )
            )
            proposed_application_id = (
                call.arguments.get("application_id")
                if isinstance(call.arguments, dict)
                else None
            )

            if (
                expected_application_id is None
                or proposed_application_id
                != expected_application_id
            ):
                operation_name = (
                    "la apertura"
                    if call.name
                    == APPLICATION_OPEN_TOOL_NAME
                    else "el enfoque"
                )

                return ChatResponse(
                    reply=(
                        f"No ejecuté {operation_name} porque "
                        "la aplicación propuesta no coincide "
                        "con la aplicación que solicitaste."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

        if (
            call.name
            == FILE_LIST_DIRECTORY_TOOL_NAME
        ):
            expected_file_arguments = (
                requested_file_list_arguments(
                    latest_message.content
                )
            )

            if expected_file_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté el listado porque no "
                        "pude identificar de forma segura "
                        "la carpeta solicitada."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # La ubicación procede del router
            # determinista, no de Ollama.
            proposal_arguments = (
                expected_file_arguments
            )

        if call.name == FILE_SEARCH_TOOL_NAME:
            expected_search_arguments = (
                requested_file_search_arguments(
                    latest_message.content
                )
            )

            if expected_search_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté la búsqueda porque "
                        "no pude identificar de forma "
                        "segura el nombre solicitado."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # La raíz y la consulta proceden del router
            # determinista, no de Ollama.
            proposal_arguments = (
                expected_search_arguments
            )

        if call.name == FILE_METADATA_TOOL_NAME:
            expected_metadata_arguments = (
                requested_file_metadata_arguments(
                    latest_message.content
                )
            )

            if expected_metadata_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté la consulta de "
                        "metadatos porque no pude "
                        "identificar de forma segura "
                        "la ruta solicitada."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # La ruta procede del router determinista,
            # no de los argumentos propuestos por Ollama.
            proposal_arguments = (
                expected_metadata_arguments
            )

        if call.name == FILE_READ_TEXT_TOOL_NAME:
            expected_read_arguments = (
                requested_file_read_text_arguments(
                    latest_message.content
                )
            )

            if expected_read_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté la lectura porque "
                        "no pude identificar de forma "
                        "segura la ruta exacta del "
                        "archivo de texto."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # La ruta procede del router determinista,
            # no de los argumentos de Ollama.
            proposal_arguments = (
                expected_read_arguments
            )

        if (
            call.name
            == PROJECT_REGISTER_TOOL_NAME
        ):
            expected_project_arguments = (
                requested_project_register_arguments(
                    latest_message.content
                )
            )

            if expected_project_arguments is None:
                return ChatResponse(
                    reply=(
                        "No preparé el registro porque "
                        "no pude identificar de forma "
                        "segura la carpeta del proyecto."
                    ),
                    model=first_turn.model,
                    duration_ms=(
                        first_turn.duration_ms
                    ),
                )

            # El nombre, la raíz y la ruta proceden
            # exclusivamente del router determinista.
            proposal_arguments = (
                expected_project_arguments
            )

        if call.name in {
            PROJECT_LIST_TOOL_NAME,
            NOTE_LIST_TOOL_NAME,
        }:
            # Estos listados usan sus valores seguros
            # predeterminados. No se aceptan argumentos
            # adicionales inventados por Ollama.
            proposal_arguments = {}

        if call.name == MEMORY_LIST_TOOL_NAME:
            if safe_memory_list_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté el listado porque no "
                        "pude preparar filtros de memoria "
                        "seguros."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # Los filtros proceden exclusivamente del
            # analizador determinista, no de Ollama.
            proposal_arguments = (
                safe_memory_list_arguments
            )

        if call.name == MEMORY_INSPECT_TOOL_NAME:
            if safe_memory_inspect_arguments is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté la consulta porque no "
                        "pude identificar de forma segura "
                        "la memoria solicitada."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # El identificador procede exclusivamente del
            # mensaje del usuario, no de Ollama.
            proposal_arguments = (
                safe_memory_inspect_arguments
            )

        if call.name == MEMORY_REMEMBER_TOOL_NAME:
            expected_memory_arguments = (
                prepare_memory_remember_arguments(
                    latest_message.content,
                    call.arguments,
                )
            )

            if expected_memory_arguments is None:
                return ChatResponse(
                    reply=(
                        "No preparé la memoria porque no "
                        "pude identificar de forma segura "
                        "el contenido exacto que solicitaste "
                        "guardar. No guardé ninguna "
                        "información."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # El contenido y el resumen proceden del
            # mensaje original. Ollama solo puede proponer
            # metadatos restringidos que después se muestran
            # al usuario para su confirmación.
            proposal_arguments = (
                expected_memory_arguments
            )

        if call.name == NOTE_CREATE_TOOL_NAME:
            expected_note_arguments = (
                requested_note_create_arguments(
                    latest_message.content
                )
            )

            if expected_note_arguments is None:
                return ChatResponse(
                    reply=(
                        "No preparé la nota porque no pude "
                        "identificar de forma segura el "
                        "contenido exacto que solicitaste "
                        "guardar."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            model_arguments = (
                call.arguments
                if isinstance(call.arguments, dict)
                else {}
            )

            title = expected_note_arguments.get(
                "title",
                model_arguments.get("title"),
            )
            content = expected_note_arguments.get(
                "content",
                model_arguments.get("content"),
            )

            if (
                not isinstance(title, str)
                or not title.strip()
                or not isinstance(content, str)
                or not content.strip()
            ):
                return ChatResponse(
                    reply=(
                        "No preparé la nota porque la "
                        "propuesta no contenía un título y "
                        "un contenido válidos. No guardé "
                        "ninguna información."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # El título explícito y el contenido proceden
            # del mensaje original, no de Ollama. Si el
            # usuario no dio un título, Ollama únicamente
            # puede proponer ese campo para confirmación.
            proposal_arguments = {
                "title": title,
                "content": content,
            }

        if call.name == NOTE_GET_TOOL_NAME:
            expected_note_id = requested_note_id(
                latest_message.content
            )

            if expected_note_id is None:
                return ChatResponse(
                    reply=(
                        "No ejecuté la consulta porque "
                        "no pude identificar de forma "
                        "segura el identificador de la "
                        "nota solicitada."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
                )

            # El identificador procede del router
            # determinista, no de Ollama.
            proposal_arguments = {
                "note_id": expected_note_id,
            }

        try:
            proposal = ToolCallProposal(
                tool_name=call.name,
                arguments=proposal_arguments,
                requested_by="model",
                created_at=datetime.now(timezone.utc),
            )
        except ValidationError:
            return ChatResponse(
                reply=(
                    "No ejecuté la operación porque la propuesta "
                    "generada no tenía un formato seguro."
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
            )

        result = await tool_runtime.run(proposal)
        activity = _tool_activity(result)

        if (
            result.status
            == ToolRunStatus.CONFIRMATION_REQUIRED
        ):
            if (
                result.tool_name
                == APPLICATION_OPEN_TOOL_NAME
            ):
                application_id = call.arguments.get(
                    "application_id"
                )
                display_name = (
                    _application_display_name(
                        application_id
                    )
                    if isinstance(
                        application_id,
                        str,
                    )
                    else None
                )

                reply = (
                    "La apertura de "
                    f"{display_name or 'la aplicación'} "
                    "está preparada, pero necesita tu "
                    "confirmación antes de ejecutarse. "
                    "Puedes aprobarla o rechazarla."
                )
            elif (
                result.tool_name
                == APPLICATION_FOCUS_TOOL_NAME
            ):
                application_id = call.arguments.get(
                    "application_id"
                )
                display_name = (
                    _application_display_name(
                        application_id
                    )
                    if isinstance(
                        application_id,
                        str,
                    )
                    else None
                )

                reply = (
                    "La solicitud para poner "
                    f"{display_name or 'la aplicación'} "
                    "en primer plano está preparada, pero "
                    "necesita tu confirmación antes de "
                    "ejecutarse. Puedes aprobarla o "
                    "rechazarla."
                )

            elif (
                result.tool_name
                == PROJECT_REGISTER_TOOL_NAME
            ):
                project_name = str(
                    proposal_arguments.get(
                        "name"
                    )
                    or "el proyecto"
                )
                relative_path = str(
                    proposal_arguments.get(
                        "relative_path"
                    )
                    or "la carpeta solicitada"
                )

                reply = (
                    "El registro del proyecto "
                    f"«{project_name}» para la carpeta "
                    f"«{relative_path}» está preparado, "
                    "pero necesita tu confirmación antes "
                    "de guardarse en NARA. Puedes "
                    "aprobarlo o rechazarlo."
                )

            elif (
                result.tool_name
                == MEMORY_REMEMBER_TOOL_NAME
            ):
                memory_type = str(
                    proposal_arguments.get(
                        "memory_type"
                    )
                    or "semantic"
                )
                sensitivity = str(
                    proposal_arguments.get(
                        "sensitivity"
                    )
                    or "standard"
                )
                summary = str(
                    proposal_arguments.get("summary")
                    or ""
                )
                content = str(
                    proposal_arguments.get("content")
                    or ""
                )
                topic = proposal_arguments.get(
                    "topic"
                )

                type_label = {
                    "semantic": "Semántica",
                    "episodic": "Episódica",
                }.get(
                    memory_type,
                    memory_type,
                )

                sensitivity_label = {
                    "standard": "Estándar",
                    "sensitive": "Sensible",
                }.get(
                    sensitivity,
                    sensitivity,
                )

                memory_lines = [
                    (
                        "La memoria personal está "
                        "preparada, pero necesita tu "
                        "confirmación antes de guardarse."
                    ),
                    "",
                    MEMORY_CONTENT_START,
                    f"• Tipo: {type_label}",
                    (
                        "• Sensibilidad: "
                        f"{sensitivity_label}"
                    ),
                ]

                if isinstance(topic, str) and topic:
                    memory_lines.append(
                        f"• Tema: {topic}"
                    )

                memory_lines.extend(
                    [
                        f"• Resumen: {summary}",
                        "• Contenido:",
                        content,
                        MEMORY_CONTENT_END,
                        "",
                        (
                            "Revisa estos datos antes de "
                            "aprobar o rechazar la memoria."
                        ),
                    ]
                )

                reply = "\n".join(memory_lines)

            elif (
                result.tool_name
                == NOTE_CREATE_TOOL_NAME
            ):
                title = _normalize_note_display_text(
                    proposal_arguments.get("title"),
                    "Sin título",
                )
                content = str(
                    proposal_arguments.get("content")
                    or ""
                )

                reply = "\n".join(
                    [
                        (
                            "La creación de la nota está "
                            "preparada, pero necesita tu "
                            "confirmación antes de guardarse."
                        ),
                        "",
                        NOTE_CONTENT_START,
                        f"• Título: {title}",
                        "• Contenido:",
                        content,
                        NOTE_CONTENT_END,
                        "",
                        (
                            "Revisa el título y el contenido "
                            "exactos antes de aprobarla o "
                            "rechazarla."
                        ),
                    ]
                )

            else:
                reply = (
                    "La operación está preparada, pero "
                    "necesita tu confirmación antes de "
                    "ejecutarse. Revisa la solicitud y "
                    "decide si deseas aprobarla o rechazarla."
                )

            return ChatResponse(
                reply=reply,
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.status != ToolRunStatus.SUCCESS
            or result.data is None
            or result.verification is None
            or not result.verification.passed
        ):
            if (
                result.tool_name
                == PROJECT_REGISTER_TOOL_NAME
            ):
                reply = (
                    "No pude registrar el proyecto. "
                    f"{result.summary}"
                )
            elif (
                result.tool_name
                == PROJECT_LIST_TOOL_NAME
            ):
                reply = (
                    "No pude consultar los proyectos. "
                    f"{result.summary}"
                )
            elif (
                result.tool_name
                == MEMORY_REMEMBER_TOOL_NAME
            ):
                reply = (
                    "No pude guardar la memoria. "
                    f"{result.summary}"
                )
            elif result.tool_name in {
                MEMORY_LIST_TOOL_NAME,
                MEMORY_INSPECT_TOOL_NAME,
            }:
                reply = (
                    "No pude consultar la memoria local. "
                    f"{result.summary}"
                )
            elif (
                result.tool_name
                == NOTE_CREATE_TOOL_NAME
            ):
                reply = (
                    "No pude guardar la nota. "
                    f"{result.summary}"
                )
            elif result.tool_name in {
                NOTE_LIST_TOOL_NAME,
                NOTE_GET_TOOL_NAME,
            }:
                reply = (
                    "No pude consultar las notas. "
                    f"{result.summary}"
                )
            else:
                reply = (
                    "No pude completar la consulta "
                    f"solicitada. {result.summary}"
                )

            return ChatResponse(
                reply=reply,
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == SYSTEM_STATUS_TOOL_NAME:
            return ChatResponse(
                reply=_build_system_status_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == SYSTEM_RESOURCES_TOOL_NAME:
            return ChatResponse(
                reply=_build_system_resources_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == SYSTEM_GPU_TOOL_NAME:
            return ChatResponse(
                reply=_build_system_gpu_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == APPLICATION_STATUS_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_application_status_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == FILE_LIST_DIRECTORY_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_file_list_directory_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == FILE_SEARCH_TOOL_NAME:
            return ChatResponse(
                reply=_build_file_search_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == FILE_METADATA_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_file_metadata_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == FILE_READ_TEXT_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_file_read_text_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == PROJECT_LIST_TOOL_NAME:
            return ChatResponse(
                reply=_build_project_list_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == PROJECT_REGISTER_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_project_register_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == MEMORY_REMEMBER_TOOL_NAME
        ):
            if (
                result.data.get("indexing_status")
                == "unavailable"
            ):
                reply = (
                    "Guardé y verifiqué la memoria "
                    "personal. El índice semántico no "
                    "estuvo disponible, pero podrá "
                    "generarse posteriormente."
                )
            else:
                reply = (
                    "Guardé, verifiqué e indexé la "
                    "memoria personal."
                )

            return ChatResponse(
                reply=reply,
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == MEMORY_LIST_TOOL_NAME:
            return ChatResponse(
                reply=build_memory_list_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == MEMORY_INSPECT_TOOL_NAME
        ):
            return ChatResponse(
                reply=build_memory_inspect_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == NOTE_CREATE_TOOL_NAME:
            return ChatResponse(
                reply=_build_note_create_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == NOTE_LIST_TOOL_NAME:
            return ChatResponse(
                reply=_build_note_list_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == NOTE_GET_TOOL_NAME:
            return ChatResponse(
                reply=_build_note_get_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == APPLICATION_FOCUS_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_application_focus_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == SYSTEM_PROCESSES_TOOL_NAME:
            return ChatResponse(
                reply=_build_system_processes_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if (
            result.tool_name
            == SYSTEM_RECENT_ERRORS_TOOL_NAME
        ):
            return ChatResponse(
                reply=_build_system_recent_errors_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        if result.tool_name == SYSTEM_DIAGNOSTICS_TOOL_NAME:
            return ChatResponse(
                reply=_build_system_diagnostics_reply(
                    result.data
                ),
                model=first_turn.model,
                duration_ms=first_turn.duration_ms,
                tool_activity=activity,
            )

        verified_result = {
            "tool_name": result.tool_name,
            "status": result.status.value,
            "data": result.data,
            "verification": {
                "passed": result.verification.passed,
                "summary": result.verification.summary,
            },
        }

        final_turn = await ollama_client.generate(
            [
                *conversation,
                first_turn.assistant_message,
                {
                    "role": "tool",
                    "tool_name": call.name,
                    "content": json.dumps(
                        verified_result,
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                },
            ]
        )

        if final_turn.tool_calls or not final_turn.content:
            raise OllamaError(
                "Ollama no generó una respuesta final válida"
            )

        return ChatResponse(
            reply=final_turn.content,
            model=final_turn.model,
            duration_ms=_combine_durations(
                first_turn,
                final_turn,
            ),
            tool_activity=activity,
        )


conversation_orchestrator = ConversationOrchestrator()