import {
    useEffect,
    useRef,
    useState,
    type FormEvent,
} from "react";
import {
    AlertTriangle,
    Check,
    LoaderCircle,
    Send,
    ShieldCheck,
    ShieldQuestion,
    X,
} from "lucide-react";

import {
    isApplicationFocusData,
    isApplicationOpenData,
    resolveToolConfirmation,
    sendChatMessage,
    type ChatToolActivity,
    type ConversationMessagePayload,
    type ToolRunResult,
    type LifecycleStatus,
    type LifecycleAction,
} from "../services/naraCore";

interface ConversationViewProps {
    coreConnected: boolean;
    ollamaReady: boolean;
    lifecycleState:
        LifecycleStatus["state"] | "unknown";
    onLifecycleAction: (
        action: LifecycleAction,
    ) => Promise<void>;
}

interface ChatMessage {
    id: string;
    role: "user" | "assistant" | "error";
    content: string;
    durationMs?: number | null;
    toolActivity?: ChatToolActivity | null;
}

interface ProjectRegisterData {
    project_id: string;
    name: string;
    root_display_name: string;
    relative_path: string;
    is_active: boolean;
    path_verified: boolean;
    already_registered: boolean;
}

function isProjectRegisterData(
    value: unknown,
): value is ProjectRegisterData {
    if (
        typeof value !== "object" ||
        value === null
    ) {
        return false;
    }

    const data = value as Record<string, unknown>;

    return (
        typeof data.project_id === "string" &&
        typeof data.name === "string" &&
        typeof data.root_display_name === "string" &&
        typeof data.relative_path === "string" &&
        typeof data.already_registered === "boolean" &&
        data.is_active === true &&
        data.path_verified === true
    );
}

interface NoteCreateData {
    note_id: string;
    title: string;
    content: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

function isNoteCreateData(
    value: unknown,
): value is NoteCreateData {
    if (
        typeof value !== "object" ||
        value === null
    ) {
        return false;
    }

    const data = value as Record<string, unknown>;

    return (
        typeof data.note_id === "string" &&
        typeof data.title === "string" &&
        typeof data.content === "string" &&
        data.is_active === true &&
        typeof data.created_at === "string" &&
        typeof data.updated_at === "string"
    );
}

const FILE_READ_CONTEXT_PLACEHOLDER = (
    "NARA mostró el contenido verificado de un archivo "
    + "de texto. El contenido del archivo se omitió "
    + "de este contexto conversacional por seguridad."
);

const NOTE_CONTENT_START = (
    "— INICIO DEL CONTENIDO DE NOTAS NO CONFIABLE —"
);

const NOTE_CONTENT_END = (
    "— FIN DEL CONTENIDO DE NOTAS NO CONFIABLE —"
);

function getToolDisplayName(toolName: string): string {
    switch (toolName) {
        case "system.inspect_status":
            return "Estado del sistema";

        case "system.inspect_resources":
            return "Recursos del sistema";

        case "system.inspect_gpu":
            return "Procesadores gráficos";

        case "system.inspect_processes":
            return "Procesos de NARA";

        case "system.inspect_recent_errors":
            return "Fallos internos";

        case "system.inspect_diagnostics":
            return "Autoanálisis del sistema";

        case "applications.inspect_status":
            return "Aplicaciones autorizadas";

        case "files.list_directory":
            return "Contenido del Escritorio";

        case "files.search":
            return "Buscar archivos";

        case "files.inspect_metadata":
            return "Consultar metadatos";

        case "files.read_text":
            return "Leer archivo de texto";

        case "applications.open":
            return "Abrir aplicación";

        case "applications.focus":
            return "Enfocar aplicación";

        case "projects.register":
            return "Registrar proyecto";

        case "projects.list":
            return "Listar proyectos";

        case "notes.create":
            return "Crear nota interna";

        case "notes.list":
            return "Listar notas internas";

        case "notes.get":
            return "Consultar nota interna";

        default:
            return "Herramienta supervisada";
    }
}

function getActivityLabel(
    activity: ChatToolActivity,
): string {
    const isConfirmedAction = (
        activity.tool_name === "applications.open" ||
        activity.tool_name === "applications.focus" ||
        activity.tool_name === "projects.register" ||
        activity.tool_name === "notes.create"
    );

    if (activity.status === "confirmation_required") {
        return "Confirmación requerida";
    }

    if (
        isConfirmedAction &&
        activity.status === "cancelled"
    ) {
        return "Rechazada";
    }

    if (activity.status === "cancelled") {
        return "Cancelado";
    }

    if (activity.status === "rejected") {
        return "Bloqueado";
    }

    if (
        activity.tool_name === "projects.register" &&
        activity.status === "success" &&
        activity.verified
    ) {
        return "Proyecto · verificado";
    }

    if (
        activity.tool_name === "notes.create" &&
        activity.status === "success" &&
        activity.verified
    ) {
        return "Nota · verificada";
    }

    if (
        isConfirmedAction &&
        activity.status === "success" &&
        activity.verified
    ) {
        return "Ejecutada · verificada";
    }

    if (activity.verified) {
        return "Verificado";
    }

    return "No verificado";
}

function formatDetectedProcesses(
    processCount: number,
): string {
    if (processCount === 1) {
        return "1 proceso autorizado en ejecución";
    }

    return (
        `${processCount} procesos autorizados ` +
        "en ejecución"
    );
}


function getApplicationOpenReply(
    result: ToolRunResult,
): string | null {
    if (
        result.tool_name !== "applications.open" ||
        result.status !== "success" ||
        result.verification?.passed !== true ||
        !isApplicationOpenData(result.data)
    ) {
        return null;
    }

    const data = result.data;
    const processDescription = (
        formatDetectedProcesses(
            data.process_count_after,
        )
    );

    if (data.was_running) {
        return (
            `${data.display_name} ya estaba en ejecución. ` +
            "Windows aceptó la solicitud de apertura y " +
            `se verificaron ${processDescription}.`
        );
    }

    return (
        `La apertura de «${data.display_name}» ` +
        "se completó correctamente. Windows aceptó " +
        "la solicitud y se verificó " +
        `${processDescription}.`
    );
}

function getApplicationFocusReply(
    result: ToolRunResult,
): string | null {
    if (
        result.tool_name !== "applications.focus" ||
        result.status !== "success" ||
        result.verification?.passed !== true ||
        !isApplicationFocusData(result.data) ||
        !result.data.foreground_after
    ) {
        return null;
    }

    const data = result.data;

    if (data.was_foreground) {
        return (
            `La ventana de «${data.display_name}» ` +
            "ya estaba en primer plano."
        );
    }

    if (data.was_minimized) {
        return (
            `La ventana de «${data.display_name}» ` +
            "fue restaurada y quedó en primer plano."
        );
    }

    return (
        `La ventana de «${data.display_name}» ` +
        "quedó en primer plano."
    );
}

function getProjectRegisterReply(
    result: ToolRunResult,
): string | null {
    if (
        result.tool_name !== "projects.register" ||
        result.status !== "success" ||
        result.verification?.passed !== true ||
        !isProjectRegisterData(result.data)
    ) {
        return null;
    }

    const data = result.data;

    const location = (
        data.relative_path === "."
            ? data.root_display_name
            : (
                `${data.root_display_name}/` +
                data.relative_path
            )
    );

    if (data.already_registered) {
        return (
            `El proyecto «${data.name}» ya estaba ` +
            "registrado y continúa activo.\n\n" +
            `• Carpeta autorizada: ${location}\n` +
            "• Estado: Activo\n\n" +
            "No fue necesario crear otro registro. " +
            "NARA no creó, movió ni modificó archivos " +
            "dentro de la carpeta."
        );
    }

    return (
        `El proyecto «${data.name}» quedó ` +
        "registrado correctamente.\n\n" +
        `• Carpeta autorizada: ${location}\n` +
        "• Estado: Activo\n\n" +
        "NARA registró la referencia en su base " +
        "de datos; no creó, movió ni modificó " +
        "archivos dentro de la carpeta."
    );
}

function getNoteCreateReply(
    result: ToolRunResult,
): string | null {
    if (
        result.tool_name !== "notes.create" ||
        result.status !== "success" ||
        result.verification?.passed !== true ||
        !isNoteCreateData(result.data)
    ) {
        return null;
    }

    const data = result.data;

    return [
        "La nota quedó guardada y verificada.",
        "",
        NOTE_CONTENT_START,
        `• Título: ${data.title}`,
        `• Identificador: ${data.note_id}`,
        NOTE_CONTENT_END,
        "",
        (
            "El identificador permite consultar "
            + "posteriormente el contenido completo."
        ),
    ].join("\n");
}

function getConfirmationReply(
    result: ToolRunResult,
): string {
    switch (result.status) {
        case "success": {
            const applicationReply = (
                getApplicationOpenReply(result)
            );

            if (applicationReply !== null) {
                return applicationReply;
            }

            const focusReply = (
                getApplicationFocusReply(result)
            );

            if (focusReply !== null) {
                return focusReply;
            }

            const projectReply = (
                getProjectRegisterReply(result)
            );

            if (projectReply !== null) {
                return projectReply;
            }

            const noteReply = (
                getNoteCreateReply(result)
            );

            if (noteReply !== null) {
                return noteReply;
            }

            return (
                "La operación confirmada se completó " +
                "correctamente y su resultado fue verificado."
            );
        }

        case "cancelled":
            if (
                result.tool_name === "projects.register"
            ) {
                return (
                    "El registro del proyecto fue rechazado " +
                    "y no se guardó ningún proyecto."
                );
            }

            if (
                result.tool_name === "notes.create"
            ) {
                return (
                    "La creación de la nota fue rechazada "
                    + "y no se guardó ninguna nota."
                );
            }

            return (
                "La operación fue rechazada y no se ejecutó."
            );

        case "rejected":
            return (
                "La operación fue bloqueada por las reglas " +
                "de seguridad de NARA."
            );

        case "failure":
            if (
                result.tool_name === "projects.register"
            ) {
                return (
                    "No fue posible registrar el proyecto. " +
                    result.summary
                );
            }

            if (
                result.tool_name === "notes.create"
            ) {
                return (
                    "No fue posible guardar la nota. "
                    + result.summary
                );
            }

            if (
                result.tool_name === "applications.focus"
            ) {
                return (
                    "No fue posible poner la aplicación en " +
                    `primer plano. ${result.summary} ` +
                    "La operación de enfoque no abre una " +
                    "aplicación que esté cerrada."
                );
            }

            return (
                "No fue posible completar la operación " +
                `confirmada. ${result.summary}`
            );

        case "confirmation_required":
            return (
                "La operación continúa esperando una " +
                "confirmación válida."
            );
    }
}

function getDurationMs(
    result: ToolRunResult,
): number | null {
    const startedAt = Date.parse(result.started_at);
    const completedAt = Date.parse(result.completed_at);

    if (
        !Number.isFinite(startedAt) ||
        !Number.isFinite(completedAt)
    ) {
        return null;
    }

    return Math.max(0, completedAt - startedAt);
}

function formatConfirmationExpiry(
    value: string | null,
): string | null {
    if (value === null) {
        return null;
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return null;
    }

    return date.toLocaleTimeString("es-EC", {
        hour: "2-digit",
        minute: "2-digit",
    });
}

function NaraPresence() {
    return (
        <div
            className="nara-presence"
            role="img"
            aria-label="Representación visual de NARA mediante nodos"
        >
            <svg
                className="presence-network"
                viewBox="0 0 240 240"
            >
                <line x1="120" y1="120" x2="120" y2="24" />
                <line x1="120" y1="120" x2="211" y2="88" />
                <line x1="120" y1="120" x2="187" y2="199" />
                <line x1="120" y1="120" x2="53" y2="199" />
                <line x1="120" y1="120" x2="29" y2="88" />

                <circle cx="120" cy="24" r="5" />
                <circle cx="211" cy="88" r="5" />
                <circle cx="187" cy="199" r="5" />
                <circle cx="53" cy="199" r="5" />
                <circle cx="29" cy="88" r="5" />
            </svg>

            <div className="presence-core">N</div>
        </div>
    );
}

export function ConversationView({
    coreConnected,
    ollamaReady,
    lifecycleState,
    onLifecycleAction,
}: ConversationViewProps) {
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [draft, setDraft] = useState("");
    const [isThinking, setIsThinking] = useState(false);
    const [
        resolvingRequestId,
        setResolvingRequestId,
    ] = useState<string | null>(null);
    const messagesRef = useRef<HTMLDivElement>(null);

    const hasPendingConfirmation = messages.some(
        (message) => (
            message.toolActivity?.status
            === "confirmation_required"
        ),
    );

    const isBusy = (
        isThinking ||
        resolvingRequestId !== null
    );
    const canChat = (
        coreConnected &&
        ollamaReady &&
        lifecycleState === "active" &&
        !hasPendingConfirmation &&
        !isBusy
    );

    useEffect(() => {
        messagesRef.current?.scrollTo({
            top: messagesRef.current.scrollHeight,
            behavior: "smooth",
        });
    }, [messages, isThinking, resolvingRequestId]);

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        const message = draft.trim();

        if (!message || !canChat) {
            return;
        }

        const userMessage: ChatMessage = {
            id: crypto.randomUUID(),
            role: "user",
            content: message,
        };

        const nextMessages = [
            ...messages,
            userMessage,
        ];

        setMessages(nextMessages);
        setDraft("");
        setIsThinking(true);

        const contextMessages: ConversationMessagePayload[] = (
            nextMessages
                .flatMap<ConversationMessagePayload>(
                    (item) => {
                        if (
                            item.role !== "user" &&
                            item.role !== "assistant"
                        ) {
                            return [];
                        }

                        const isFileReadResponse = (
                            item.role === "assistant" &&
                            item.toolActivity?.tool_name
                                === "files.read_text"
                        );

                        const contextMessage:
                            ConversationMessagePayload = {
                                role: item.role,
                                content: (
                                    isFileReadResponse
                                        ? FILE_READ_CONTEXT_PLACEHOLDER
                                        : item.content
                                ),
                            };

                        return [contextMessage];
                    },
                )
                .slice(-12)
        );

        try {
            const response = await sendChatMessage(
                contextMessages
            );

            setMessages((current) => [
                ...current,
                {
                    id: crypto.randomUUID(),
                    role: "assistant",
                    content: response.reply,
                    durationMs: response.duration_ms,
                    toolActivity: response.tool_activity,
                },
            ]);
        if (
                response.lifecycle_action
                !== null
            ) {
                await onLifecycleAction(
                    response.lifecycle_action,
                );
            }
        } catch (error) {
            const content = (
                error instanceof Error
                    ? error.message
                    : (
                        "Ocurrió un error inesperado "
                        + "al hablar con NARA"
                    )
            );

            setMessages((current) => [
                ...current,
                {
                    id: crypto.randomUUID(),
                    role: "error",
                    content,
                },
            ]);
        } finally {
            setIsThinking(false);
        }
    }

    async function handleConfirmation(
        messageId: string,
        activity: ChatToolActivity,
        approved: boolean,
    ) {
        if (
            lifecycleState !== "active" ||
            activity.request_id === null ||
            resolvingRequestId !== null
        ) {
            return;
        }

        const requestId = activity.request_id;

        setResolvingRequestId(requestId);

        try {
            const result = await resolveToolConfirmation(
                requestId,
                approved,
            );
            const verification = result.verification;
            const resolvedActivity: ChatToolActivity = {
                tool_name: result.tool_name,
                status: result.status,
                verified: (
                    verification?.passed ?? false
                ),
                summary: (
                    verification?.summary ??
                    result.summary
                ),
                request_id: result.request_id,
                confirmation_expires_at: null,
            };

            setMessages((current) => [
                ...current.map((message) => {
                    if (message.id !== messageId) {
                        return message;
                    }

                    return {
                        ...message,
                        toolActivity: resolvedActivity,
                    };
                }),
                {
                    id: crypto.randomUUID(),
                    role: "assistant",
                    content: getConfirmationReply(result),
                    durationMs: getDurationMs(result),
                },
            ]);
        } catch (error) {
            const content = (
                error instanceof Error
                    ? error.message
                    : (
                        "No fue posible resolver "
                        + "la confirmación"
                    )
            );

            setMessages((current) => [
                ...current,
                {
                    id: crypto.randomUUID(),
                    role: "error",
                    content,
                },
            ]);
        } finally {
            setResolvingRequestId(null);
        }
    }

    const placeholder = !coreConnected
        ? "Inicia el núcleo local para continuar..."
        : lifecycleState === "unknown"
            ? "Comprobando el estado de NARA..."
            : lifecycleState === "resting"
                ? "NARA está en reposo..."
                : !ollamaReady
                ? "Esperando la conexión con Ollama..."
                : hasPendingConfirmation
                    ? "Resuelve la confirmación pendiente..."
                    : isThinking
                    ? "NARA está procesando tu mensaje..."
                    : resolvingRequestId !== null
                        ? "Resolviendo la confirmación..."
                        : "Escribe un mensaje para NARA...";

    return (
        <section className="conversation-view">
            {messages.length === 0 ? (
                <div className="welcome-content">
                    <NaraPresence />

                    <p className="assistant-name">NARA</p>
                    <h2>La conversación está preparada.</h2>
                    <p>
                        Puedes iniciar la primera sesión desde
                        la interfaz. NARA responderá utilizando
                        el modelo local instalado en tu equipo.
                    </p>

                    <div className="capability-list">
                        <span>Procesamiento local</span>
                        <span>Modelo llama3.1</span>
                        <span>Sin memoria persistente</span>
                    </div>
                </div>
            ) : (
                <div
                    className="messages"
                    ref={messagesRef}
                >
                    {messages.map((message) => {
                        const activity = (
                            message.toolActivity
                        );
                        const confirmationPending = (
                            activity?.status
                            === "confirmation_required"
                        );
                        const resolvingThis = (
                            activity?.request_id != null &&
                            activity.request_id
                            === resolvingRequestId
                        );
                        const expiresAt = (
                            activity
                                ? formatConfirmationExpiry(
                                    activity
                                        .confirmation_expires_at,
                                )
                                : null
                        );

                        return (
                            <article
                                key={message.id}
                                className={
                                    `message ${message.role}`
                                }
                            >
                                <div className="message-author">
                                    {message.role === "user"
                                        ? "ADRIÁN"
                                        : message.role
                                            === "assistant"
                                            ? "NARA"
                                            : "ERROR"}
                                </div>

                                <p>{message.content}</p>

                                {message.role === "assistant" &&
                                    activity != null && (
                                    <>
                                        <div
                                            className={
                                                `message-tool-activity ${
                                                    confirmationPending
                                                        ? "pending"
                                                        : activity
                                                            .verified
                                                            ? "verified"
                                                            : "unverified"
                                                }`
                                            }
                                            title={
                                                activity.summary
                                            }
                                        >
                                            {confirmationPending ? (
                                                <ShieldQuestion
                                                    size={15}
                                                    aria-hidden="true"
                                                />
                                            ) : activity.verified ? (
                                                <ShieldCheck
                                                    size={15}
                                                    aria-hidden="true"
                                                />
                                            ) : (
                                                <AlertTriangle
                                                    size={15}
                                                    aria-hidden="true"
                                                />
                                            )}

                                            <span>
                                                {getToolDisplayName(
                                                    activity
                                                        .tool_name,
                                                )}
                                            </span>

                                            <strong>
                                                {getActivityLabel(
                                                    activity,
                                                )}
                                            </strong>
                                        </div>

                                        {confirmationPending &&
                                            activity.request_id != null && (
                                            <div
                                                className={
                                                    "message-confirmation"
                                                }
                                                aria-live="polite"
                                            >
                                                {expiresAt != null && (
                                                    <span>
                                                        Disponible hasta
                                                        {" "}
                                                        {expiresAt}
                                                    </span>
                                                )}

                                                <div
                                                    className={
                                                        "confirmation-actions"
                                                    }
                                                >
                                                    <button
                                                        type="button"
                                                        className="reject"
                                                        disabled={
                                                            lifecycleState !== "active" ||
                                                            resolvingRequestId
                                                            !== null
                                                        }
                                                        onClick={() => {
                                                            void handleConfirmation(
                                                                message.id,
                                                                activity,
                                                                false,
                                                            );
                                                        }}
                                                    >
                                                        <X
                                                            size={15}
                                                            aria-hidden="true"
                                                        />
                                                        Rechazar
                                                    </button>

                                                    <button
                                                        type="button"
                                                        className="approve"
                                                        disabled={
                                                            lifecycleState !== "active" ||
                                                            resolvingRequestId
                                                            !== null
                                                        }
                                                        onClick={() => {
                                                            void handleConfirmation(
                                                                message.id,
                                                                activity,
                                                                true,
                                                            );
                                                        }}
                                                    >
                                                        {resolvingThis ? (
                                                            <LoaderCircle
                                                                className={
                                                                    "loading-icon"
                                                                }
                                                                size={15}
                                                                aria-hidden={
                                                                    "true"
                                                                }
                                                            />
                                                        ) : (
                                                            <Check
                                                                size={15}
                                                                aria-hidden={
                                                                    "true"
                                                                }
                                                            />
                                                        )}
                                                        {resolvingThis
                                                            ? "Procesando"
                                                            : "Aprobar"}
                                                    </button>
                                                </div>
                                            </div>
                                        )}
                                    </>
                                )}

                                {message.role === "assistant" &&
                                    typeof message.durationMs
                                    === "number" && (
                                    <span
                                        className="message-duration"
                                    >
                                        {(
                                            message.durationMs /
                                            1000
                                        ).toFixed(1)} s
                                    </span>
                                )}

                                {message.role === "error" && (
                                    <AlertTriangle
                                        size={16}
                                        aria-hidden="true"
                                    />
                                )}
                            </article>
                        );
                    })}

                    {isThinking && (
                        <div
                            className="thinking-message"
                            aria-live="polite"
                        >
                            <LoaderCircle size={17} />
                            NARA está pensando…
                        </div>
                    )}
                </div>
            )}

            <div className="composer-area">
                <form
                    className="composer"
                    onSubmit={handleSubmit}
                >
                    <textarea
                        aria-label="Mensaje para NARA"
                        placeholder={placeholder}
                        rows={2}
                        value={draft}
                        disabled={
                            !coreConnected ||
                            !ollamaReady ||
                            lifecycleState !== "active" ||
                            hasPendingConfirmation ||
                            isBusy
                        }
                        onChange={(event) => {
                            setDraft(
                                event.currentTarget.value
                            );
                        }}
                        onKeyDown={(event) => {
                            if (
                                event.key === "Enter" &&
                                !event.shiftKey
                            ) {
                                event.preventDefault();
                                event.currentTarget.form
                                    ?.requestSubmit();
                            }
                        }}
                    />

                    <button
                        type="submit"
                        disabled={
                            !canChat ||
                            !draft.trim()
                        }
                        aria-label="Enviar mensaje"
                        title="Enviar mensaje"
                    >
                        {isBusy ? (
                            <LoaderCircle
                                className="loading-icon"
                                size={19}
                            />
                        ) : (
                            <Send size={19} />
                        )}
                    </button>
                </form>

                <p className="composer-note">
                    Contexto temporal de hasta 12 mensajes ·
                    No se guarda al cerrar NARA
                </p>
            </div>
        </section>
    );
}