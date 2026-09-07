export interface CoreHealth {
    service: string;
    display_name: string;
    version: string;
    status: "online";
    timestamp: string;
}

const CORE_URL = "http://127.0.0.1:8765";

function isCoreHealth(value: unknown): value is CoreHealth {
    if (typeof value !== "object" || value === null) {
        return false;
    }

    const health = value as Record<string, unknown>;

    return (
        health.service === "nara-core" &&
        health.display_name === "NARA" &&
        typeof health.version === "string" &&
        health.status === "online" &&
        typeof health.timestamp === "string"
    );
}

export async function fetchCoreHealth(
    signal?: AbortSignal,
    ): Promise<CoreHealth> {
    const response = await fetch(`${CORE_URL}/health`, {
        method: "GET",
        headers: {
        Accept: "application/json",
        },
        cache: "no-store",
        signal,
    });

    if (!response.ok) {
        throw new Error(`El núcleo respondió con el código ${response.status}`);
    }

    const data: unknown = await response.json();

    if (!isCoreHealth(data)) {
        throw new Error("El núcleo devolvió una respuesta no válida");
    }

    return data;
}