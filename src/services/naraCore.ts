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
}

export interface ConversationMessagePayload {
    role: "user" | "assistant";
    content: string;
}

const CORE_URL = "http://127.0.0.1:8765";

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
        (typeof value.duration_ms === "number" || value.duration_ms === null)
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
    const response = await fetch(`${CORE_URL}/ollama/status`, {
        method: "GET",
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal,
    });

    if (!response.ok) {
        throw new Error(await readError(response));
    }

    const data: unknown = await response.json();

    if (!isOllamaStatus(data)) {
        throw new Error("Ollama devolvió un estado no válido");
    }

    return data;
}

export async function sendChatMessage(
    messages: ConversationMessagePayload[],
    ): Promise<ChatResponse> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 125_000);

    try {
        const response = await fetch(`${CORE_URL}/chat`, {
        method: "POST",
        headers: {
            Accept: "application/json",
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ messages }),
        signal: controller.signal,
        });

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