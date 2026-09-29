import { invoke } from "@tauri-apps/api/core";

export interface CoreHealth {
    service: string;
    display_name: string;
    version: string;
    status: "online";
    timestamp: string;
}

export interface OllamaStatus {
    service: "ollama";
    online: boolean;
    model: string;
    model_available: boolean;
}

export interface LifecycleStatus {
    state: "active" | "resting";
    active_operation_count: number;
    active_tool_run_count: number;
    pending_confirmation_count: number;
    is_busy: boolean;
    can_rest: boolean;
    can_shutdown: boolean;
}

export type LifecycleAction =
    "enter_rest";

export interface ChatResponse {
    reply: string;
    model: string;
    duration_ms: number | null;
    tool_activity: ChatToolActivity | null;
    lifecycle_action: LifecycleAction | null;
}

export type ToolRunStatus =
    | "success"
    | "failure"
    | "cancelled"
    | "confirmation_required"
    | "rejected";

export interface ChatToolActivity {
    tool_name: string;
    status: ToolRunStatus;
    verified: boolean;
    summary: string;
    request_id: string | null;
    confirmation_expires_at: string | null;
}

export interface ToolRunResult {
    request_id: string;
    tool_name: string;
    status: ToolRunStatus;
    summary: string;
    data: Record<string, unknown> | null;
    verification: ToolVerification | null;
    confirmation_expires_at: string | null;
    started_at: string;
    completed_at: string;
}

export interface ApplicationOpenData {
    captured_at: string;
    application_id: string;
    display_name: string;
    launch_accepted: boolean;
    was_running: boolean;
    running_after: boolean;
    process_count_before: number;
    process_count_after: number;
    access_denied_count: number;
}

export interface ApplicationFocusData {
    captured_at: string;
    application_id: string;
    display_name: string;
    visible_window_count: number;
    was_foreground: boolean;
    was_minimized: boolean;
    restore_requested: boolean;
    focus_request_sent: boolean;
    focus_api_accepted: boolean;
    foreground_after: boolean;
    access_denied_count: number;
}

export interface SystemStatusData {
    core_online: boolean;
    ollama_online: boolean;
    database_online: boolean;
}

export interface ToolVerification {
    passed: boolean;
    summary: string;
    evidence: Record<string, unknown>;
}

export interface SystemStatusRunResult {
    request_id: string;
    tool_name: "system.inspect_status";
    status: ToolRunStatus;
    summary: string;
    data: SystemStatusData | null;
    verification: ToolVerification | null;
    started_at: string;
    completed_at: string;
}

export interface SystemResourcesData {
    captured_at: string;
    cpu: {
        usage_percent: number;
        physical_cores: number | null;
        logical_cores: number;
    };
    memory: {
        total_bytes: number;
        available_bytes: number;
        used_percent: number;
    };
    storage: {
        path: string;
        total_bytes: number;
        free_bytes: number;
        used_percent: number;
    };
}

export interface SystemResourcesRunResult {
    request_id: string;
    tool_name: "system.inspect_resources";
    status: ToolRunStatus;
    summary: string;
    data: SystemResourcesData | null;
    verification: ToolVerification | null;
    started_at: string;
    completed_at: string;
}

export type GpuVendor =
    | "nvidia"
    | "amd"
    | "intel"
    | "unknown";

export type NvidiaSmiStatus =
    | "success"
    | "unavailable"
    | "query_failed";

export interface SystemGpuAdapter {
    name: string;
    vendor: GpuVendor;
    windows_reported_memory_bytes: number | null;
    driver_version: string | null;
    video_processor: string | null;
}

export interface NvidiaGpuMetrics {
    index: number;
    name: string;
    driver_version: string | null;
    memory_total_mib: number | null;
    memory_used_mib: number | null;
    memory_free_mib: number | null;
    utilization_percent: number | null;
    temperature_c: number | null;
    power_draw_w: number | null;
}

export interface SystemGpuData {
    captured_at: string;
    adapters: SystemGpuAdapter[];
    nvidia_smi: {
        status: NvidiaSmiStatus;
        gpus: NvidiaGpuMetrics[];
    };
}

export interface SystemGpuRunResult {
    request_id: string;
    tool_name: "system.inspect_gpu";
    status: ToolRunStatus;
    summary: string;
    data: SystemGpuData | null;
    verification: ToolVerification | null;
    started_at: string;
    completed_at: string;
}

export interface ConversationMessagePayload {
    role: "user" | "assistant";
    content: string;
}

const CORE_URL = "http://127.0.0.1:8765";

let cachedSessionToken: string | null = null;
let pendingSessionToken: Promise<string> | null = null;

async function getSessionToken(
    forceRefresh = false,
): Promise<string> {
    if (forceRefresh) {
        cachedSessionToken = null;
    }

    if (cachedSessionToken !== null) {
        return cachedSessionToken;
    }

    if (pendingSessionToken !== null) {
        return pendingSessionToken;
    }

    pendingSessionToken = invoke<string>(
        "read_session_token",
    )
        .then((token) => {
            const isValid = /^[A-Za-z0-9_-]{32,256}$/.test(
                token,
            );

            if (!isValid) {
                throw new Error(
                    "La credencial local tiene un formato inválido",
                );
            }

            cachedSessionToken = token;
            return token;
        })
        .finally(() => {
            pendingSessionToken = null;
        });

    return pendingSessionToken;
}

async function authenticatedFetch(
    input: string,
    init: RequestInit,
): Promise<Response> {
    for (let attempt = 0; attempt < 2; attempt += 1) {
        const token = await getSessionToken(attempt === 1);
        const headers = new Headers(init.headers);

        headers.set("X-NARA-Session", token);

        const response = await fetch(input, {
            ...init,
            headers,
        });

        if (response.status !== 401 || attempt === 1) {
            return response;
        }

        cachedSessionToken = null;
    }

    throw new Error(
        "No fue posible autenticar la sesión de NARA",
    );
}

function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === "object" && value !== null;
}

function isCoreHealth(value: unknown): value is CoreHealth {
    return (
        isRecord(value) &&
        value.service === "nara-core" &&
        value.display_name === "NARA" &&
        typeof value.version === "string" &&
        value.status === "online" &&
        typeof value.timestamp === "string"
    );
}

function isOllamaStatus(value: unknown): value is OllamaStatus {
    return (
        isRecord(value) &&
        value.service === "ollama" &&
        typeof value.online === "boolean" &&
        typeof value.model === "string" &&
        typeof value.model_available === "boolean"
    );
}

function isNonNegativeInteger(
    value: unknown,
): value is number {
    return (
        typeof value === "number" &&
        Number.isInteger(value) &&
        value >= 0
    );
}


function isLifecycleStatus(
    value: unknown,
): value is LifecycleStatus {
    return (
        isRecord(value) &&
        (
            value.state === "active" ||
            value.state === "resting"
        ) &&
        isNonNegativeInteger(
            value.active_operation_count,
        ) &&
        isNonNegativeInteger(
            value.active_tool_run_count,
        ) &&
        isNonNegativeInteger(
            value.pending_confirmation_count,
        ) &&
        typeof value.is_busy === "boolean" &&
        typeof value.can_rest === "boolean" &&
        typeof value.can_shutdown === "boolean"
    );
}

function isChatResponse(value: unknown): value is ChatResponse {
    return (
        isRecord(value) &&
        typeof value.reply === "string" &&
        typeof value.model === "string" &&
        (
            typeof value.duration_ms === "number" ||
            value.duration_ms === null
        ) &&
        (
            value.tool_activity === null ||
            isChatToolActivity(value.tool_activity)
        ) &&
        (
            value.lifecycle_action === null ||
            value.lifecycle_action === "enter_rest"
        )
    );
}

function isToolRunStatus(value: unknown): value is ToolRunStatus {
    return (
        value === "success" ||
        value === "failure" ||
        value === "cancelled" ||
        value === "confirmation_required" ||
        value === "rejected"
    );
}

function isChatToolActivity(
    value: unknown,
): value is ChatToolActivity {
    return (
        isRecord(value) &&
        typeof value.tool_name === "string" &&
        isToolRunStatus(value.status) &&
        typeof value.verified === "boolean" &&
        typeof value.summary === "string" &&
        (
            typeof value.request_id === "string" ||
            value.request_id === null
        ) &&
        (
            typeof value.confirmation_expires_at === "string" ||
            value.confirmation_expires_at === null
        )
    );
}

function isSystemStatusData(
    value: unknown,
): value is SystemStatusData {
    return (
        isRecord(value) &&
        typeof value.core_online === "boolean" &&
        typeof value.ollama_online === "boolean" &&
        typeof value.database_online === "boolean"
    );
}

function isToolVerification(
    value: unknown,
): value is ToolVerification {
    return (
        isRecord(value) &&
        typeof value.passed === "boolean" &&
        typeof value.summary === "string" &&
        isRecord(value.evidence)
    );
}

export function isApplicationOpenData(
    value: unknown,
): value is ApplicationOpenData {
    return (
        isRecord(value) &&
        typeof value.captured_at === "string" &&
        typeof value.application_id === "string" &&
        typeof value.display_name === "string" &&
        typeof value.launch_accepted === "boolean" &&
        typeof value.was_running === "boolean" &&
        typeof value.running_after === "boolean" &&
        typeof value.process_count_before === "number" &&
        Number.isInteger(value.process_count_before) &&
        value.process_count_before >= 0 &&
        typeof value.process_count_after === "number" &&
        Number.isInteger(value.process_count_after) &&
        value.process_count_after >= 0 &&
        typeof value.access_denied_count === "number" &&
        Number.isInteger(value.access_denied_count) &&
        value.access_denied_count >= 0
    );
}

export function isApplicationFocusData(
    value: unknown,
): value is ApplicationFocusData {
    return (
        isRecord(value) &&
        typeof value.captured_at === "string" &&
        typeof value.application_id === "string" &&
        typeof value.display_name === "string" &&
        typeof value.visible_window_count === "number" &&
        Number.isInteger(value.visible_window_count) &&
        value.visible_window_count >= 1 &&
        typeof value.was_foreground === "boolean" &&
        typeof value.was_minimized === "boolean" &&
        typeof value.restore_requested === "boolean" &&
        typeof value.focus_request_sent === "boolean" &&
        typeof value.focus_api_accepted === "boolean" &&
        typeof value.foreground_after === "boolean" &&
        typeof value.access_denied_count === "number" &&
        Number.isInteger(value.access_denied_count) &&
        value.access_denied_count >= 0
    );
}

function isToolRunResult(
    value: unknown,
): value is ToolRunResult {
    return (
        isRecord(value) &&
        typeof value.request_id === "string" &&
        typeof value.tool_name === "string" &&
        isToolRunStatus(value.status) &&
        typeof value.summary === "string" &&
                (
            value.data === null ||
            (
                value.tool_name === "applications.open"
                    ? isApplicationOpenData(value.data)
                    : value.tool_name === "applications.focus"
                        ? isApplicationFocusData(value.data)
                        : isRecord(value.data)
            )
        ) &&
        (
            value.verification === null ||
            isToolVerification(value.verification)
        ) &&
        (
            typeof value.confirmation_expires_at === "string" ||
            value.confirmation_expires_at === null
        ) &&
        typeof value.started_at === "string" &&
        typeof value.completed_at === "string"
    );
}

function isSystemStatusRunResult(
    value: unknown,
): value is SystemStatusRunResult {
    return (
        isRecord(value) &&
        typeof value.request_id === "string" &&
        value.tool_name === "system.inspect_status" &&
        isToolRunStatus(value.status) &&
        typeof value.summary === "string" &&
        (
            value.data === null ||
            isSystemStatusData(value.data)
        ) &&
        (
            value.verification === null ||
            isToolVerification(value.verification)
        ) &&
        typeof value.started_at === "string" &&
        typeof value.completed_at === "string"
    );
}

function isSystemResourcesData(
    value: unknown,
): value is SystemResourcesData {
    return (
        isRecord(value) &&
        typeof value.captured_at === "string" &&
        isRecord(value.cpu) &&
        typeof value.cpu.usage_percent === "number" &&
        (
            typeof value.cpu.physical_cores === "number" ||
            value.cpu.physical_cores === null
        ) &&
        typeof value.cpu.logical_cores === "number" &&
        isRecord(value.memory) &&
        typeof value.memory.total_bytes === "number" &&
        typeof value.memory.available_bytes === "number" &&
        typeof value.memory.used_percent === "number" &&
        isRecord(value.storage) &&
        typeof value.storage.path === "string" &&
        typeof value.storage.total_bytes === "number" &&
        typeof value.storage.free_bytes === "number" &&
        typeof value.storage.used_percent === "number"
    );
}

function isSystemResourcesRunResult(
    value: unknown,
): value is SystemResourcesRunResult {
    return (
        isRecord(value) &&
        typeof value.request_id === "string" &&
        value.tool_name === "system.inspect_resources" &&
        isToolRunStatus(value.status) &&
        typeof value.summary === "string" &&
        (
            value.data === null ||
            isSystemResourcesData(value.data)
        ) &&
        (
            value.verification === null ||
            isToolVerification(value.verification)
        ) &&
        typeof value.started_at === "string" &&
        typeof value.completed_at === "string"
    );
}

function isNullableString(
    value: unknown,
): value is string | null {
    return typeof value === "string" || value === null;
}

function isNullableNumber(
    value: unknown,
): value is number | null {
    return typeof value === "number" || value === null;
}

function isGpuVendor(value: unknown): value is GpuVendor {
    return (
        value === "nvidia" ||
        value === "amd" ||
        value === "intel" ||
        value === "unknown"
    );
}

function isNvidiaSmiStatus(
    value: unknown,
): value is NvidiaSmiStatus {
    return (
        value === "success" ||
        value === "unavailable" ||
        value === "query_failed"
    );
}

function isSystemGpuAdapter(
    value: unknown,
): value is SystemGpuAdapter {
    return (
        isRecord(value) &&
        typeof value.name === "string" &&
        isGpuVendor(value.vendor) &&
        isNullableNumber(
            value.windows_reported_memory_bytes,
        ) &&
        isNullableString(value.driver_version) &&
        isNullableString(value.video_processor)
    );
}

function isNvidiaGpuMetrics(
    value: unknown,
): value is NvidiaGpuMetrics {
    return (
        isRecord(value) &&
        typeof value.index === "number" &&
        typeof value.name === "string" &&
        isNullableString(value.driver_version) &&
        isNullableNumber(value.memory_total_mib) &&
        isNullableNumber(value.memory_used_mib) &&
        isNullableNumber(value.memory_free_mib) &&
        isNullableNumber(value.utilization_percent) &&
        isNullableNumber(value.temperature_c) &&
        isNullableNumber(value.power_draw_w)
    );
}

function isSystemGpuData(
    value: unknown,
): value is SystemGpuData {
    return (
        isRecord(value) &&
        typeof value.captured_at === "string" &&
        Array.isArray(value.adapters) &&
        value.adapters.length > 0 &&
        value.adapters.every(isSystemGpuAdapter) &&
        isRecord(value.nvidia_smi) &&
        isNvidiaSmiStatus(value.nvidia_smi.status) &&
        Array.isArray(value.nvidia_smi.gpus) &&
        value.nvidia_smi.gpus.every(isNvidiaGpuMetrics)
    );
}

function isSystemGpuRunResult(
    value: unknown,
): value is SystemGpuRunResult {
    return (
        isRecord(value) &&
        typeof value.request_id === "string" &&
        value.tool_name === "system.inspect_gpu" &&
        isToolRunStatus(value.status) &&
        typeof value.summary === "string" &&
        (
            value.data === null ||
            isSystemGpuData(value.data)
        ) &&
        (
            value.verification === null ||
            isToolVerification(value.verification)
        ) &&
        typeof value.started_at === "string" &&
        typeof value.completed_at === "string"
    );
}

async function readError(response: Response): Promise<string> {
    const data: unknown = await response.json().catch(() => null);

    if (isRecord(data) && typeof data.detail === "string") {
        return data.detail;
    }

    return `El núcleo respondió con el código ${response.status}`;
}

export async function fetchCoreHealth(
    signal?: AbortSignal,
    ): Promise<CoreHealth> {
    const response = await fetch(`${CORE_URL}/health`, {
        method: "GET",
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal,
    });

    if (!response.ok) {
        throw new Error(await readError(response));
    }

    const data: unknown = await response.json();

    if (!isCoreHealth(data)) {
        throw new Error("El núcleo devolvió un estado no válido");
    }

    return data;
}

export async function fetchOllamaStatus(
    signal?: AbortSignal,
    ): Promise<OllamaStatus> {
    const response = await authenticatedFetch(
        `${CORE_URL}/ollama/status`,
        {
            method: "GET",
            headers: { Accept: "application/json" },
            cache: "no-store",
            signal,
        },
    );

    if (!response.ok) {
        throw new Error(await readError(response));
    }

    const data: unknown = await response.json();

    if (!isOllamaStatus(data)) {
        throw new Error("Ollama devolvió un estado no válido");
    }

    return data;
}

export async function fetchLifecycleStatus(
    signal?: AbortSignal,
): Promise<LifecycleStatus> {
    const response = await authenticatedFetch(
        `${CORE_URL}/lifecycle/status`,
        {
            method: "GET",
            headers: {
                Accept: "application/json",
            },
            cache: "no-store",
            signal,
        },
    );

    if (!response.ok) {
        throw new Error(await readError(response));
    }

    const data: unknown = await response.json();

    if (!isLifecycleStatus(data)) {
        throw new Error(
            "El núcleo devolvió un estado de ciclo de vida no válido",
        );
    }

    return data;
}

async function requestLifecycleTransition(
    action:
        | "rest"
        | "wake"
        | "prepare-shutdown",
): Promise<LifecycleStatus> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        10_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/lifecycle/${action}`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                },
                cache: "no-store",
                signal: controller.signal,
            },
        );

        if (!response.ok) {
            throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isLifecycleStatus(data)) {
            throw new Error(
                "El núcleo devolvió una transición "
                + "de ciclo de vida no válida",
            );
        }

        return data;
    } catch (error) {
        if (
            error instanceof DOMException &&
            error.name === "AbortError"
        ) {
            throw new Error(
                "El cambio de estado de NARA "
                + "tardó demasiado en responder",
            );
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}


export async function enterRestMode():
Promise<LifecycleStatus> {
    return requestLifecycleTransition("rest");
}


export async function wakeFromRest():
Promise<LifecycleStatus> {
    return requestLifecycleTransition("wake");
}

export async function prepareShutdown():
Promise<LifecycleStatus> {
    return requestLifecycleTransition(
        "prepare-shutdown",
    );
}

export async function runSystemStatus():
Promise<SystemStatusRunResult> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        15_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/tools/run`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    tool_name: "system.inspect_status",
                    arguments: {},
                    requested_by: "user",
                    created_at: new Date().toISOString(),
                }),
                signal: controller.signal,
            },
        );

        if (!response.ok) {
            throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isSystemStatusRunResult(data)) {
            throw new Error(
                "El diagnóstico devolvió un resultado no válido",
            );
        }

        return data;
    } catch (error) {
        if (
            error instanceof DOMException &&
            error.name === "AbortError"
        ) {
            throw new Error(
                "El diagnóstico tardó demasiado en responder",
            );
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

export async function runSystemResources():
Promise<SystemResourcesRunResult> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        15_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/tools/run`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    tool_name: "system.inspect_resources",
                    arguments: {},
                    requested_by: "user",
                    created_at: new Date().toISOString(),
                }),
                signal: controller.signal,
            },
        );

        if (!response.ok) {
            throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isSystemResourcesRunResult(data)) {
            throw new Error(
                "La lectura de recursos no es válida",
            );
        }

        return data;
    } catch (error) {
        if (
            error instanceof DOMException &&
            error.name === "AbortError"
        ) {
            throw new Error(
                "La lectura de recursos tardó demasiado",
            );
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

export async function runSystemGpu():
Promise<SystemGpuRunResult> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        20_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/tools/run`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    tool_name: "system.inspect_gpu",
                    arguments: {},
                    requested_by: "user",
                    created_at: new Date().toISOString(),
                }),
                signal: controller.signal,
            },
        );

        if (!response.ok) {
            throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isSystemGpuRunResult(data)) {
            throw new Error(
                "La consulta de GPU devolvió un resultado no válido",
            );
        }

        return data;
    } catch (error) {
        if (
            error instanceof DOMException &&
            error.name === "AbortError"
        ) {
            throw new Error(
                "La consulta de GPU tardó demasiado",
            );
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

export async function sendChatMessage(
    messages: ConversationMessagePayload[],
    ): Promise<ChatResponse> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        250_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/chat`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ messages }),
                signal: controller.signal,
            },
        );

        if (!response.ok) {
        throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isChatResponse(data)) {
        throw new Error("NARA devolvió una respuesta no válida");
        }

        return data;
    } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
        throw new Error("NARA tardó demasiado en responder");
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

export async function resolveToolConfirmation(
    requestId: string,
    approved: boolean,
): Promise<ToolRunResult> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(
        () => controller.abort(),
        130_000,
    );

    try {
        const response = await authenticatedFetch(
            `${CORE_URL}/tools/confirmations/${encodeURIComponent(
                requestId,
            )}`,
            {
                method: "POST",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    approved,
                }),
                signal: controller.signal,
            },
        );

        if (!response.ok) {
            throw new Error(await readError(response));
        }

        const data: unknown = await response.json();

        if (!isToolRunResult(data)) {
            throw new Error(
                "NARA devolvió un resultado de confirmación "
                + "no válido",
            );
        }

        return data;
    } catch (error) {
        if (
            error instanceof DOMException &&
            error.name === "AbortError"
        ) {
            throw new Error(
                "La operación confirmada tardó demasiado",
            );
        }

        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}