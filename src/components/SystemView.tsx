import { useEffect, useState } from "react";
import {
    Cpu,
    Database,
    RefreshCw,
    Server,
    ShieldCheck,
} from "lucide-react";

import {
    runSystemStatus,
    type SystemStatusRunResult,
} from "../services/naraCore";

interface SystemViewProps {
    coreConnected: boolean;
}

function getErrorMessage(error: unknown): string {
    return error instanceof Error
        ? error.message
        : "No fue posible ejecutar el diagnóstico.";
}

export function SystemView({
    coreConnected,
    }: SystemViewProps) {
    const [result, setResult] =
        useState<SystemStatusRunResult | null>(null);
    const [errorMessage, setErrorMessage] = useState<string | null>(
        null,
    );
    const [isLoading, setIsLoading] = useState(false);

    useEffect(() => {
        if (!coreConnected) {
        setResult(null);
        setErrorMessage(null);
        setIsLoading(false);
        }
    }, [coreConnected]);

    async function handleDiagnostic() {
        if (!coreConnected || isLoading) {
        return;
        }

        setIsLoading(true);
        setErrorMessage(null);

        try {
        const nextResult = await runSystemStatus();

        setResult(nextResult);

        if (
            nextResult.status !== "success" ||
            nextResult.data === null ||
            nextResult.verification?.passed !== true
        ) {
            setErrorMessage(
            nextResult.status === "success"
                ? "El diagnóstico no entregó un resultado verificado."
                : nextResult.summary,
            );
        }
        } catch (error) {
        setResult(null);
        setErrorMessage(getErrorMessage(error));
        } finally {
        setIsLoading(false);
        }
    }

    const statusData = result?.data ?? null;
    const verified =
        result?.status === "success" &&
        result.verification?.passed === true;

    const components = [
        {
        id: "core",
        label: "Núcleo local",
        description: "API y supervisor principal de NARA.",
        icon: Server,
        value: statusData?.core_online,
        },
        {
        id: "ollama",
        label: "Ollama",
        description: "Servicio local del modelo conversacional.",
        icon: Cpu,
        value: statusData?.ollama_online,
        },
        {
        id: "database",
        label: "SQLite",
        description: "Base local de auditoría y configuración.",
        icon: Database,
        value: statusData?.database_online,
        },
    ];

    return (
        <section className="system-view">
        <div className="system-overview">
            <header className="system-heading">
            <div className="system-heading-copy">
                <p className="assistant-name">DIAGNÓSTICO LOCAL</p>
                <h2>Estado del sistema</h2>
                <p>
                Ejecuta una comprobación supervisada de los componentes
                fundamentales de NARA.
                </p>
            </div>

            <button
                type="button"
                className="system-action"
                disabled={!coreConnected || isLoading}
                onClick={handleDiagnostic}
            >
                <RefreshCw
                size={17}
                className={isLoading ? "loading-icon" : undefined}
                />
                {isLoading ? "Comprobando..." : "Ejecutar diagnóstico"}
            </button>
            </header>

            {!coreConnected && (
            <div className="system-alert error" role="status">
                El núcleo local debe estar conectado para ejecutar esta
                herramienta.
            </div>
            )}

            {errorMessage !== null && (
            <div className="system-alert error" role="alert">
                {errorMessage}
            </div>
            )}

            <div className="system-grid">
            {components.map(
                ({
                id,
                label,
                description,
                icon: ComponentIcon,
                value,
                }) => {
                const stateClass =
                    value === true
                    ? "online"
                    : value === false
                        ? "offline"
                        : "pending";

                const stateLabel =
                    value === true
                    ? "Disponible"
                    : value === false
                        ? "No disponible"
                        : "Sin comprobar";

                return (
                    <article className="system-card" key={id}>
                    <div className="system-card-header">
                        <div className="system-card-icon">
                        <ComponentIcon size={21} strokeWidth={1.7} />
                        </div>

                        <span
                        className={`system-card-state ${stateClass}`}
                        >
                        <span aria-hidden="true" />
                        {stateLabel}
                        </span>
                    </div>

                    <h3>{label}</h3>
                    <p>{description}</p>
                    </article>
                );
                },
            )}
            </div>

            <article
            className={`verification-card ${
                verified ? "verified" : ""
            }`}
            >
            <div className="verification-icon">
                <ShieldCheck size={23} strokeWidth={1.7} />
            </div>

            <div className="verification-details">
                <p className="assistant-name">VERIFICACIÓN</p>
                <strong>
                {verified
                    ? "Resultado comprobado"
                    : "Pendiente de comprobación"}
                </strong>
                <p>
                {result?.verification?.summary ??
                    "Ejecuta el diagnóstico para obtener una lectura verificada."}
                </p>

                {result !== null && (
                <span className="system-timestamp">
                    Última comprobación:{" "}
                    {new Date(result.completed_at).toLocaleString(
                    "es-EC",
                    )}
                </span>
                )}
            </div>
            </article>
        </div>
        </section>
    );
}