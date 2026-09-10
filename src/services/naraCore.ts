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

export interface ChatResponse {
    reply: string;
    model: string;
    duration_ms: number | null;
    tool_activity: ChatToolActivity | null;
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
        typeof value.summary === "string"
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