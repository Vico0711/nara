import { useState } from "react";
import {
  Activity,
  Cpu,
  MessageSquareText,
  Network,
  NotebookPen,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import "./App.css";

import { useCoreStatus } from "./hooks/useCoreStatus";
import { useOllamaStatus } from "./hooks/useOllamaStatus";
import { ConversationView } from "./components/ConversationView";
import { SystemView } from "./components/SystemView";


type SectionId = "conversation" | "notes" | "activity" | "system";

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
    description: "Espacio principal para comunicarte con NARA.",
    icon: MessageSquareText,
  },
  {
    id: "notes",
    label: "Notas",
    description: "Recuerdos y notas aprobadas por el usuario.",
    icon: NotebookPen,
  },
  {
    id: "activity",
    label: "Actividad",
    description: "Registro comprensible de acciones realizadas.",
    icon: Activity,
  },
  {
    id: "system",
    label: "Sistema",
    description: "Diagnóstico y estado técnico del asistente.",
    icon: Cpu,
  },
];

function App() {
  const [activeSection, setActiveSection] =
    useState<SectionId>("conversation");

    const coreState = useCoreStatus();
    const coreConnected = coreState === "online";
    const ollamaState = useOllamaStatus(coreConnected);
    const ollamaReady = ollamaState === "ready";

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

  const currentSection =
    sections.find((section) => section.id === activeSection) ?? sections[0];

  const ActiveIcon = currentSection.icon;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-mark" aria-label="NARA">
          <Network size={23} />
        </div>

        <nav className="navigation" aria-label="Navegación principal">
          {sections.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className={`nav-button ${activeSection === id ? "active" : ""}`}
              aria-current={activeSection === id ? "page" : undefined}
              title={label}
              onClick={() => setActiveSection(id)}
            >
              <Icon size={21} strokeWidth={1.8} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <span className="version-label">0.1</span>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="section-path">NARA / FASE 1</p>
            <h1>{currentSection.label}</h1>
          </div>

          <div className={`core-state ${coreState}`}>
            <span aria-hidden="true" />
            {coreStateLabel}
          </div>
        </header>

        <main className="content">
          <div
            className="conversation-container"
            hidden={activeSection !== "conversation"}
          >
            <ConversationView
              coreConnected={coreConnected}
              ollamaReady={ollamaReady}
            />
          </div>

          {activeSection === "system" && (
            <SystemView coreConnected={coreConnected} />
          )}

          {activeSection !== "conversation" &&
            activeSection !== "system" && (
              <section className="placeholder-view">
                <div className="placeholder-icon">
                  <ActiveIcon size={30} strokeWidth={1.6} />
                </div>

                <p className="assistant-name">MÓDULO PREPARADO</p>
                <h2>{currentSection.label}</h2>
                <p>{currentSection.description}</p>
                <span>
                  Su funcionalidad se habilitará progresivamente.
                </span>
              </section>
            )}
        </main>
      </section>

      <aside className="context-panel">
        <div>
          <p className="panel-label">Estado actual</p>
          <h2>Componentes</h2>
        </div>

        <ul className="status-list">
          <li>
            <span>Aplicación de escritorio</span>
            <strong className="ready">Activa</strong>
          </li>
          <li>
            <span>Núcleo local</span>
            <strong className={coreConnected ? "ready" : ""}>
              {coreState === "checking"
                ? "Comprobando"
                : coreConnected
                  ? "Conectado"
                  : "Desconectado"}
            </strong>
          </li>
          <li>
            <span>Ollama</span>
            <strong className={ollamaReady ? "ready" : ""}>
              {ollamaStateLabel}
            </strong>
          </li>
          <li>
            <span>Memoria</span>
            <strong>Deshabilitada</strong>
          </li>
          <li>
            <span>ARGOS</span>
            <strong>Planeado</strong>
          </li>
        </ul>

        <div className="security-notice">
          <ShieldCheck size={20} />
          <div>
            <strong>Permisos controlados</strong>
            <p>NARA solo ejecuta operaciones autorizadas y verificadas.</p>
          </div>
        </div>
      </aside>
    </div>
  );
}

export default App;