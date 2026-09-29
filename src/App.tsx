import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";

import {
  Activity,
  AlertTriangle,
  Cpu,
  LoaderCircle,
  MessageSquareText,
  Moon,
  Network,
  Power,
  NotebookPen,
  ShieldCheck,
  Sun,
  X,
  type LucideIcon,
} from "lucide-react";

import "./App.css";

import { ConversationView } from "./components/ConversationView";
import { SystemView } from "./components/SystemView";
import { useCoreStatus } from "./hooks/useCoreStatus";
import { useOllamaStatus } from "./hooks/useOllamaStatus";

import {
  enterRestMode,
  fetchLifecycleStatus,
  prepareShutdown,
  wakeFromRest,
  type LifecycleStatus,
  type LifecycleAction,
} from "./services/naraCore";


type SectionId =
  | "conversation"
  | "notes"
  | "activity"
  | "system";


interface Section {
  id: SectionId;
  label: string;
  description: string;
  icon: LucideIcon;
}


const sections: Section[] = [
  {
    id: "conversation",
    label: "Conversación",
    description:
      "Espacio principal para comunicarte con NARA.",
    icon: MessageSquareText,
  },
  {
    id: "notes",
    label: "Notas",
    description:
      "Recuerdos y notas aprobadas por el usuario.",
    icon: NotebookPen,
  },
  {
    id: "activity",
    label: "Actividad",
    description:
      "Registro comprensible de acciones realizadas.",
    icon: Activity,
  },
  {
    id: "system",
    label: "Sistema",
    description:
      "Diagnóstico y estado técnico del asistente.",
    icon: Cpu,
  },
];


function App() {
  const [
    activeSection,
    setActiveSection,
  ] = useState<SectionId>("conversation");

  const [
    lifecycleStatus,
    setLifecycleStatus,
  ] = useState<LifecycleStatus | null>(null);

  const [
    lifecycleError,
    setLifecycleError,
  ] = useState<string | null>(null);

  const [
    isLifecycleChanging,
    setIsLifecycleChanging,
  ] = useState(false);

  const [
    isShutdownPreparing,
    setIsShutdownPreparing,
  ] = useState(false);

  const shutdownInProgressRef =
    useRef(false);

  const coreState = useCoreStatus();
  const coreConnected = coreState === "online";

  const ollamaState = useOllamaStatus(
    coreConnected,
  );
  const ollamaReady = ollamaState === "ready";

  const lifecycleState:
    LifecycleStatus["state"] | "unknown" = (
      lifecycleStatus?.state ?? "unknown"
    );

  const isResting =
    lifecycleState === "resting";

  const ollamaStateLabel = {
    checking: "Comprobando",
    ready: "Conectado",
    "missing-model": "Modelo ausente",
    offline: "Sin conexión",
  }[ollamaState];

  const coreStateLabel = {
    checking: "Comprobando núcleo",
    online: "Núcleo conectado",
    offline: "Núcleo sin conexión",
  }[coreState];

  useEffect(() => {
    if (!coreConnected) {
      setLifecycleStatus(null);
      setLifecycleError(null);
      return;
    }

    const controller = new AbortController();

    setLifecycleStatus(null);
    setLifecycleError(null);

    void fetchLifecycleStatus(
      controller.signal,
    )
      .then((status) => {
        setLifecycleStatus(status);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return;
        }

        setLifecycleError(
          error instanceof Error
            ? error.message
            : (
                "No fue posible consultar "
                + "el estado de NARA"
              ),
        );
      });

    return () => {
      controller.abort();
    };
  }, [coreConnected]);

  const currentSection = (
    sections.find(
      (section) =>
        section.id === activeSection,
    ) ?? sections[0]
  );

  const ActiveIcon = currentSection.icon;

  async function handleLifecycleToggle() {
    if (
      !coreConnected ||
      lifecycleState === "unknown" ||
      isLifecycleChanging
    ) {
      return;
    }

    setIsLifecycleChanging(true);
    setLifecycleError(null);

    try {
      const nextStatus = isResting
        ? await wakeFromRest()
        : await enterRestMode();

      setLifecycleStatus(nextStatus);
    } catch (error) {
      setLifecycleError(
        error instanceof Error
          ? error.message
          : (
              "No fue posible cambiar "
              + "el estado de NARA"
            ),
      );
    } finally {
      setIsLifecycleChanging(false);
    }
  }

  async function handleLifecycleAction(
    action: LifecycleAction,
  ) {
    if (
      action !== "enter_rest" ||
      lifecycleState !== "active"
    ) {
      return;
    }

    await handleLifecycleToggle();
  }

  const handleSafeShutdown = useCallback(
    async () => {
      if (shutdownInProgressRef.current) {
        return;
      }

      if (!coreConnected) {
        setLifecycleError(
          "No es posible comprobar si NARA puede "
          + "cerrarse porque el núcleo local no "
          + "está conectado.",
        );
        return;
      }

      if (isLifecycleChanging) {
        setLifecycleError(
          "Espera a que termine el cambio de "
          + "estado antes de cerrar NARA.",
        );
        return;
      }

      shutdownInProgressRef.current = true;
      setIsShutdownPreparing(true);
      setLifecycleError(null);

      try {
        const status = await prepareShutdown();

        setLifecycleStatus(status);

        await invoke(
          "close_desktop_window",
        );
      } catch (error) {
        shutdownInProgressRef.current = false;
        setIsShutdownPreparing(false);

        setLifecycleError(
          error instanceof Error
            ? error.message
            : typeof error === "string"
              ? error
              : (
                  "No fue posible cerrar "
                  + "la aplicación."
                ),
        );
      }
    },
    [
      coreConnected,
      isLifecycleChanging,
    ],
  );

  useEffect(() => {
    let disposed = false;
    let stopListening:
      (() => void) | undefined;

    const appWindow = getCurrentWindow();

    void appWindow
      .onCloseRequested((event) => {
        event.preventDefault();

        void handleSafeShutdown();
      })
      .then((unlisten) => {
        if (disposed) {
          unlisten();
          return;
        }

        stopListening = unlisten;
      })
      .catch((error: unknown) => {
        if (disposed) {
          return;
        }

        setLifecycleError(
          error instanceof Error
            ? error.message
            : (
                "No fue posible activar el "
                + "cierre seguro de la ventana."
              ),
        );
      });

    return () => {
      disposed = true;
      stopListening?.();
    };
  }, [handleSafeShutdown]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div
          className="brand-mark"
          aria-label="NARA"
        >
          <Network size={23} />
        </div>

        <nav
          className="navigation"
          aria-label="Navegación principal"
        >
          {sections.map(
            ({
              id,
              label,
              icon: Icon,
            }) => (
              <button
                key={id}
                type="button"
                className={
                  `nav-button ${
                    activeSection === id
                      ? "active"
                      : ""
                  }`
                }
                aria-current={
                  activeSection === id
                    ? "page"
                    : undefined
                }
                title={label}
                onClick={() => {
                  setActiveSection(id);
                }}
              >
                <Icon
                  size={21}
                  strokeWidth={1.8}
                />
                <span>{label}</span>
              </button>
            ),
          )}
        </nav>

        <span className="version-label">
          0.1
        </span>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="section-path">
              NARA / FASE 1
            </p>
            <h1>{currentSection.label}</h1>
          </div>

          <div className="topbar-actions">
            <button
              type="button"
              className={
                `lifecycle-control ${
                  lifecycleState
                }`
              }
              disabled={
                !coreConnected ||
                lifecycleState === "unknown" ||
                isLifecycleChanging
              }
              onClick={() => {
                void handleLifecycleToggle();
              }}
            >
              {isLifecycleChanging ? (
                <LoaderCircle
                  className="loading-icon"
                  size={16}
                  aria-hidden="true"
                />
              ) : isResting ? (
                <Sun
                  size={16}
                  aria-hidden="true"
                />
              ) : (
                <Moon
                  size={16}
                  aria-hidden="true"
                />
              )}

              {isLifecycleChanging
                ? "Cambiando estado"
                : isResting
                  ? "Despertar"
                  : "Entrar en reposo"}
            </button>

            <button
              type="button"
              className={
                "lifecycle-control shutdown"
              }
              disabled={
                isShutdownPreparing ||
                isLifecycleChanging
              }
              onClick={() => {
                void handleSafeShutdown();
              }}
            >
              {isShutdownPreparing ? (
                <LoaderCircle
                  className="loading-icon"
                  size={16}
                  aria-hidden="true"
                />
              ) : (
                <Power
                  size={16}
                  aria-hidden="true"
                />
              )}

              {isShutdownPreparing
                ? "Cerrando..."
                : "Cerrar NARA"}
            </button>

            <div
              className={
                `core-state ${coreState}`
              }
            >
              <span aria-hidden="true" />
              {coreStateLabel}
            </div>
          </div>
        </header>

        <main className="content">
          <div
            className="conversation-container"
            hidden={
              activeSection !== "conversation" ||
              isResting
            }
          >
          <ConversationView
            coreConnected={coreConnected}
            ollamaReady={ollamaReady}
            lifecycleState={lifecycleState}
            onLifecycleAction={
              handleLifecycleAction
            }
          />
          </div>

          {!isResting &&
            activeSection === "system" && (
              <SystemView
                coreConnected={coreConnected}
              />
            )}

          {!isResting &&
            activeSection !== "conversation" &&
            activeSection !== "system" && (
              <section className="placeholder-view">
                <div className="placeholder-icon">
                  <ActiveIcon
                    size={30}
                    strokeWidth={1.6}
                  />
                </div>

                <p className="assistant-name">
                  MÓDULO PREPARADO
                </p>

                <h2>
                  {currentSection.label}
                </h2>

                <p>
                  {currentSection.description}
                </p>

                <span>
                  Su funcionalidad se habilitará
                  progresivamente.
                </span>
              </section>
            )}

          {isResting && (
            <section
              className="rest-view"
              aria-live="polite"
            >
              <div className="rest-symbol">
                <Moon
                  size={34}
                  strokeWidth={1.5}
                />
              </div>

              <p className="assistant-name">
                NARA
              </p>

              <h2>NARA está en reposo.</h2>

              <p>
                Las conversaciones y herramientas
                están temporalmente suspendidas. El
                núcleo permanece disponible únicamente
                para supervisión y reactivación.
              </p>

              <button
                type="button"
                className="wake-button"
                disabled={isLifecycleChanging}
                onClick={() => {
                  void handleLifecycleToggle();
                }}
              >
                {isLifecycleChanging ? (
                  <LoaderCircle
                    className="loading-icon"
                    size={17}
                    aria-hidden="true"
                  />
                ) : (
                  <Sun
                    size={17}
                    aria-hidden="true"
                  />
                )}

                {isLifecycleChanging
                  ? "Despertando..."
                  : "Despertar a NARA"}
              </button>
            </section>
          )}
        </main>
      </section>

      <aside className="context-panel">
        <div>
          <p className="panel-label">
            Estado actual
          </p>
          <h2>Componentes</h2>
        </div>

        <ul className="status-list">
          <li>
            <span>
              Aplicación de escritorio
            </span>

            <strong
              className={
                isResting
                  ? "resting"
                  : "ready"
              }
            >
              {isResting
                ? "En reposo"
                : "Activa"}
            </strong>
          </li>

          <li>
            <span>Núcleo local</span>

            <strong
              className={
                coreConnected
                  ? "ready"
                  : ""
              }
            >
              {coreState === "checking"
                ? "Comprobando"
                : coreConnected
                  ? "Conectado"
                  : "Desconectado"}
            </strong>
          </li>

          <li>
            <span>Ollama</span>

            <strong
              className={
                ollamaReady
                  ? "ready"
                  : ""
              }
            >
              {ollamaStateLabel}
            </strong>
          </li>

          <li>
            <span>Memoria</span>
            <strong className="ready">
              Básica
            </strong>
          </li>

          <li>
            <span>ARGOS</span>
            <strong>Planeado</strong>
          </li>
        </ul>

        <div className="security-notice">
          <ShieldCheck size={20} />

          <div>
            <strong>
              Permisos controlados
            </strong>

            <p>
              NARA solo ejecuta operaciones
              autorizadas y verificadas.
            </p>
          </div>
        </div>
      </aside>

      {lifecycleError !== null && (
        <div
          className="lifecycle-toast"
          role="alert"
        >
          <AlertTriangle
            size={17}
            aria-hidden="true"
          />

          <span>{lifecycleError}</span>

          <button
            type="button"
            aria-label="Cerrar aviso"
            onClick={() => {
              setLifecycleError(null);
            }}
          >
            <X
              size={15}
              aria-hidden="true"
            />
          </button>
        </div>
      )}
    </div>
  );
}


export default App;