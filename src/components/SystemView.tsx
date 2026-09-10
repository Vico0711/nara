import { useEffect, useState } from "react";
import {
    Cpu,
    Database,
    HardDrive,
    MemoryStick,
    RefreshCw,
    Server,
    ShieldCheck,
} from "lucide-react";

import {
    runSystemResources,
    runSystemStatus,
    type SystemResourcesRunResult,
    type SystemStatusRunResult,
} from "../services/naraCore";

interface SystemViewProps {
    coreConnected: boolean;
}

function getErrorMessage(error: unknown): string {
    return error instanceof Error
        ? error.message
        : "No fue posible completar la operación.";
}

function formatBytes(value: number): string {
    const gigabytes = value / 1024 ** 3;

    return `${new Intl.NumberFormat("es-EC", {
        maximumFractionDigits: 1,
    }).format(gigabytes)} GB`;
}

function formatPercent(value: number): string {
    return `${new Intl.NumberFormat("es-EC", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
    }).format(value)} %`;
}

function meterWidth(value: number | undefined): string {
    if (value === undefined) {
        return "0%";
    }

    return `${Math.min(100, Math.max(0, value))}%`;
}

export function SystemView({
    coreConnected,
    }: SystemViewProps) {
    const [statusResult, setStatusResult] =
        useState<SystemStatusRunResult | null>(null);
    const [resourcesResult, setResourcesResult] =
        useState<SystemResourcesRunResult | null>(null);

    const [statusError, setStatusError] =
        useState<string | null>(null);
    const [resourcesError, setResourcesError] =
        useState<string | null>(null);

    const [isCheckingStatus, setIsCheckingStatus] =
        useState(false);
    const [isCheckingResources, setIsCheckingResources] =
        useState(false);

    const isBusy =
        isCheckingStatus || isCheckingResources;

    useEffect(() => {
        if (!coreConnected) {
        setStatusResult(null);
        setResourcesResult(null);
        setStatusError(null);
        setResourcesError(null);
        setIsCheckingStatus(false);
        setIsCheckingResources(false);
        }
    }, [coreConnected]);

    async function handleStatusDiagnostic() {
        if (!coreConnected || isBusy) {
        return;
        }

        setIsCheckingStatus(true);
        setStatusError(null);

        try {
        const nextResult = await runSystemStatus();

        setStatusResult(nextResult);

        if (
            nextResult.status !== "success" ||
            nextResult.data === null ||
            nextResult.verification?.passed !== true
        ) {
            setStatusError(
            nextResult.status === "success"
                ? "El diagnóstico no entregó un resultado verificado."
                : nextResult.summary,
            );
        }
        } catch (error) {
        setStatusResult(null);
        setStatusError(getErrorMessage(error));
        } finally {
        setIsCheckingStatus(false);
        }
    }

    async function handleResourcesDiagnostic() {
        if (!coreConnected || isBusy) {
        return;
        }

        setIsCheckingResources(true);
        setResourcesError(null);

        try {
        const nextResult = await runSystemResources();

        setResourcesResult(nextResult);

        if (
            nextResult.status !== "success" ||
            nextResult.data === null ||
            nextResult.verification?.passed !== true
        ) {
            setResourcesError(
            nextResult.status === "success"
                ? "La lectura no entregó métricas verificadas."
                : nextResult.summary,
            );
        }
        } catch (error) {
        setResourcesResult(null);
        setResourcesError(getErrorMessage(error));
        } finally {
        setIsCheckingResources(false);
        }
    }

    const statusData = statusResult?.data ?? null;
    const resources = resourcesResult?.data ?? null;

    const statusVerified =
        statusResult?.status === "success" &&
        statusResult.verification?.passed === true;

    const resourcesVerified =
        resourcesResult?.status === "success" &&
        resourcesResult.verification?.passed === true;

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
                Comprueba los componentes fundamentales mediante una
                operación supervisada.
                </p>
            </div>

            <button
                type="button"
                className="system-action"
                disabled={!coreConnected || isBusy}
                onClick={handleStatusDiagnostic}
            >
                <RefreshCw
                size={17}
                className={
                    isCheckingStatus ? "loading-icon" : undefined
                }
                />
                {isCheckingStatus
                ? "Comprobando..."
                : "Comprobar componentes"}
            </button>
            </header>

            {!coreConnected && (
            <div className="system-alert error" role="status">
                El núcleo local debe estar conectado para ejecutar las
                herramientas.
            </div>
            )}

            {statusError !== null && (
            <div className="system-alert error" role="alert">
                {statusError}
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
                statusVerified ? "verified" : ""
            }`}
            >
            <div className="verification-icon">
                <ShieldCheck size={23} strokeWidth={1.7} />
            </div>

            <div className="verification-details">
                <p className="assistant-name">VERIFICACIÓN</p>
                <strong>
                {statusVerified
                    ? "Resultado comprobado"
                    : "Pendiente de comprobación"}
                </strong>
                <p>
                {statusResult?.verification?.summary ??
                    "Ejecuta la comprobación para obtener una lectura verificada."}
                </p>

                {statusResult !== null && (
                <span className="system-timestamp">
                    Última comprobación:{" "}
                    {new Date(
                    statusResult.completed_at,
                    ).toLocaleString("es-EC")}
                </span>
                )}
            </div>
            </article>

            <section className="system-subsection">
            <header className="system-subheading">
                <div>
                <p className="assistant-name">
                    RECURSOS DEL EQUIPO
                </p>
                <h2>Rendimiento actual</h2>
                <p>
                    Obtén una captura puntual de CPU, RAM y
                    almacenamiento principal.
                </p>
                </div>

                <button
                type="button"
                className="system-action"
                disabled={!coreConnected || isBusy}
                onClick={handleResourcesDiagnostic}
                >
                <RefreshCw
                    size={17}
                    className={
                    isCheckingResources
                        ? "loading-icon"
                        : undefined
                    }
                />
                {isCheckingResources
                    ? "Midiendo..."
                    : "Medir recursos"}
                </button>
            </header>

            {resourcesError !== null && (
                <div className="system-alert error" role="alert">
                {resourcesError}
                </div>
            )}

            <div className="resource-grid">
                <article className="resource-card">
                <div className="resource-card-header">
                    <Cpu size={20} />
                    <span>CPU</span>
                </div>

                <strong className="resource-value">
                    {resources
                    ? formatPercent(
                        resources.cpu.usage_percent,
                        )
                    : "—"}
                </strong>

                <div className="resource-meter">
                    <span
                    style={{
                        width: meterWidth(
                        resources?.cpu.usage_percent,
                        ),
                    }}
                    />
                </div>

                <p className="resource-detail">
                    {resources
                    ? `${resources.cpu.physical_cores ?? "—"} físicos · ${
                        resources.cpu.logical_cores
                        } lógicos`
                    : "Núcleos sin comprobar"}
                </p>
                </article>

                <article className="resource-card">
                <div className="resource-card-header">
                    <MemoryStick size={20} />
                    <span>Memoria RAM</span>
                </div>

                <strong className="resource-value">
                    {resources
                    ? formatPercent(
                        resources.memory.used_percent,
                        )
                    : "—"}
                </strong>

                <div className="resource-meter">
                    <span
                    style={{
                        width: meterWidth(
                        resources?.memory.used_percent,
                        ),
                    }}
                    />
                </div>

                <p className="resource-detail">
                    {resources
                    ? `${formatBytes(
                        resources.memory.available_bytes,
                        )} disponibles de ${formatBytes(
                        resources.memory.total_bytes,
                        )}`
                    : "Capacidad sin comprobar"}
                </p>
                </article>

                <article className="resource-card">
                <div className="resource-card-header">
                    <HardDrive size={20} />
                    <span>Almacenamiento</span>
                </div>

                <strong className="resource-value">
                    {resources
                    ? formatPercent(
                        resources.storage.used_percent,
                        )
                    : "—"}
                </strong>

                <div className="resource-meter">
                    <span
                    style={{
                        width: meterWidth(
                        resources?.storage.used_percent,
                        ),
                    }}
                    />
                </div>

                <p className="resource-detail">
                    {resources
                    ? `${formatBytes(
                        resources.storage.free_bytes,
                        )} libres de ${formatBytes(
                        resources.storage.total_bytes,
                        )} · ${resources.storage.path}`
                    : "Unidad sin comprobar"}
                </p>
                </article>
            </div>

            <article
                className={`verification-card ${
                resourcesVerified ? "verified" : ""
                }`}
            >
                <div className="verification-icon">
                <ShieldCheck size={23} strokeWidth={1.7} />
                </div>

                <div className="verification-details">
                <p className="assistant-name">
                    VERIFICACIÓN DE RECURSOS
                </p>
                <strong>
                    {resourcesVerified
                    ? "Métricas comprobadas"
                    : "Pendiente de medición"}
                </strong>
                <p>
                    {resourcesResult?.verification?.summary ??
                    "Ejecuta la medición para obtener datos actuales."}
                </p>

                {resourcesResult !== null && (
                    <span className="system-timestamp">
                    Captura:{" "}
                    {new Date(
                        resourcesResult.completed_at,
                    ).toLocaleString("es-EC")}
                    </span>
                )}
                </div>
            </article>
            </section>
        </div>
        </section>
    );
}