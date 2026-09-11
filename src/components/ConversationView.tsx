import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    AlertTriangle,
    LoaderCircle,
    Send,
    ShieldCheck,
} from "lucide-react";

import {
    sendChatMessage,
    type ChatToolActivity,
    type ConversationMessagePayload,
} from "../services/naraCore";

interface ConversationViewProps {
    coreConnected: boolean;
    ollamaReady: boolean;
}

interface ChatMessage {
    id: string;
    role: "user" | "assistant" | "error";
    content: string;
    durationMs?: number | null;
    toolActivity?: ChatToolActivity | null;
}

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

        default:
            return "Herramienta supervisada";
    }
}

function NaraPresence() {
    return (
        <div
        className="nara-presence"
        role="img"
        aria-label="Representación visual de NARA mediante nodos"
        >
        <svg className="presence-network" viewBox="0 0 240 240">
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
    }: ConversationViewProps) {
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [draft, setDraft] = useState("");
    const [isThinking, setIsThinking] = useState(false);
    const messagesRef = useRef<HTMLDivElement>(null);

    const canChat = coreConnected && ollamaReady && !isThinking;

    useEffect(() => {
        messagesRef.current?.scrollTo({
        top: messagesRef.current.scrollHeight,
        behavior: "smooth",
        });
    }, [messages, isThinking]);

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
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

    const nextMessages = [...messages, userMessage];

    setMessages(nextMessages);
    setDraft("");
    setIsThinking(true);

    const contextMessages: ConversationMessagePayload[] = nextMessages
        .flatMap((item) => {
        if (item.role === "user" || item.role === "assistant") {
            return [
            {
                role: item.role,
                content: item.content,
            },
            ];
        }

        return [];
        })
        .slice(-12);

    try {
        const response = await sendChatMessage(contextMessages);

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
    } catch (error) {
        const content =
        error instanceof Error
            ? error.message
            : "Ocurrió un error inesperado al hablar con NARA";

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

    const placeholder = !coreConnected
        ? "Inicia el núcleo local para continuar..."
        : !ollamaReady
        ? "Esperando la conexión con Ollama..."
        : isThinking
            ? "NARA está procesando tu mensaje..."
            : "Escribe un mensaje para NARA...";

    return (
        <section className="conversation-view">
        {messages.length === 0 ? (
            <div className="welcome-content">
            <NaraPresence />

            <p className="assistant-name">NARA</p>
            <h2>La conversación está preparada.</h2>
            <p>
                Puedes iniciar la primera sesión desde la interfaz. NARA responderá
                utilizando el modelo local instalado en tu equipo.
            </p>

            <div className="capability-list">
                <span>Procesamiento local</span>
                <span>Modelo llama3.1</span>
                <span>Sin memoria persistente</span>
            </div>
            </div>
        ) : (
            <div className="messages" ref={messagesRef}>
            {messages.map((message) => (
                <article
                key={message.id}
                className={`message ${message.role}`}
                >
                <div className="message-author">
                    {message.role === "user"
                    ? "ADRIÁN"
                    : message.role === "assistant"
                        ? "NARA"
                        : "ERROR"}
                </div>

                <p>{message.content}</p>

                {message.role === "assistant" &&
                    message.toolActivity != null && (
                    <div
                        className={`message-tool-activity ${
                            message.toolActivity.verified
                                ? "verified"
                                : "unverified"
                        }`}
                        title={message.toolActivity.summary}
                    >
                        {message.toolActivity.verified ? (
                            <ShieldCheck size={15} aria-hidden="true" />
                        ) : (
                            <AlertTriangle size={15} aria-hidden="true" />
                        )}

                        <span>
                            {getToolDisplayName(
                                message.toolActivity.tool_name,
                            )}
                        </span>

                        <strong>
                            {message.toolActivity.verified
                                ? "Verificado"
                                : "No verificado"}
                        </strong>
                    </div>
                )}

                {message.role === "assistant" &&
                    typeof message.durationMs === "number" && (
                    <span className="message-duration">
                        {(message.durationMs / 1000).toFixed(1)} s
                    </span>
                    )}

                {message.role === "error" && (
                    <AlertTriangle size={16} aria-hidden="true" />
                )}
                </article>
            ))}

            {isThinking && (
                <div className="thinking-message" aria-live="polite">
                <LoaderCircle size={17} />
                NARA está pensando…
                </div>
            )}
            </div>
        )}

        <div className="composer-area">
            <form className="composer" onSubmit={handleSubmit}>
            <textarea
                aria-label="Mensaje para NARA"
                placeholder={placeholder}
                rows={2}
                value={draft}
                disabled={!coreConnected || !ollamaReady || isThinking}
                onChange={(event) => setDraft(event.currentTarget.value)}
                onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                }
                }}
            />

            <button
                type="submit"
                disabled={!canChat || !draft.trim()}
                aria-label="Enviar mensaje"
                title="Enviar mensaje"
            >
                {isThinking ? (
                <LoaderCircle className="loading-icon" size={19} />
                ) : (
                <Send size={19} />
                )}
            </button>
            </form>

            <p className="composer-note">
            Contexto temporal de hasta 12 mensajes · No se guarda al cerrar NARA
            </p>
        </div>
        </section>
    );
}