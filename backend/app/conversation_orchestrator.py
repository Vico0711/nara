import json
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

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

from .tool_intent_router import select_tool_names

MAX_TOOL_CALLS_PER_MESSAGE = 1

SYSTEM_STATUS_TOOL_NAME = "system.inspect_status"

SYSTEM_RESOURCES_TOOL_NAME = "system.inspect_resources"
SYSTEM_GPU_TOOL_NAME = "system.inspect_gpu"
BYTES_PER_GIB = 1024 ** 3
SYSTEM_PROCESSES_TOOL_NAME = "system.inspect_processes"
SYSTEM_RECENT_ERRORS_TOOL_NAME = (
    "system.inspect_recent_errors"
)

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
    )


class ConversationOrchestrator:
    async def chat(
        self,
        messages: list[ConversationMessage],
    ) -> ChatResponse:
        conversation = [
            {
                "role": message.role,
                "content": message.content,
            }
            for message in messages
        ]
        
        selected_tool_names = select_tool_names(messages)
        selected_tools = _available_ollama_tools(
            selected_tool_names
        )

        first_turn = await ollama_client.generate(
            conversation,
            tools=selected_tools or None,
        )

        if not first_turn.tool_calls:
            if selected_tool_names:
                return ChatResponse(
                    reply=(
                        "Identifiqué que solicitaste una comprobación, "
                        "pero no pude iniciar la herramienta de forma "
                        "segura. No asumiré el estado de los componentes."
                    ),
                    model=first_turn.model,
                    duration_ms=first_turn.duration_ms,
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

        try:
            proposal = ToolCallProposal(
                tool_name=call.name,
                arguments=call.arguments,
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
            result.status != ToolRunStatus.SUCCESS
            or result.data is None
            or result.verification is None
            or not result.verification.passed
        ):
            return ChatResponse(
                reply=(
                    "No pude completar la consulta solicitada. "
                    f"{result.summary}"
                ),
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