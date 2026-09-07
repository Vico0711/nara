import { useState } from "react";
import {
  Activity,
  Cpu,
  MessageSquareText,
  Network,
  NotebookPen,
  Send,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import "./App.css";

import { useCoreStatus } from "./hooks/useCoreStatus";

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

function App() {
  const [activeSection, setActiveSection] =
    useState<SectionId>("conversation");

    const coreState = useCoreStatus();
    const coreConnected = coreState === "online";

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
            <p className="section-path">NARA / FASE 0</p>
            <h1>{currentSection.label}</h1>
          </div>

          <div className={`core-state ${coreState}`}>
            <span aria-hidden="true" />
            {coreStateLabel}
          </div>
        </header>

        <main className="content">
          {activeSection === "conversation" ? (
            <section className="conversation-view">
              <div className="welcome-content">
                <NaraPresence />

                <p className="assistant-name">NARA</p>
                <h2>La interfaz está preparada.</h2>
                <p>
                  {coreState === "checking"
                    ? "Comprobando la disponibilidad del núcleo local..."
                    : coreConnected
                      ? "El núcleo local está conectado. El siguiente paso será integrar el modelo de conversación."
                      : "El núcleo local no está respondiendo. Inícialo para habilitar las funciones de NARA."}
                </p>

                <div className="capability-list">
                  <span>Interfaz local</span>
                  <span>Nodos de bajo consumo</span>
                  <span>Acciones con permisos</span>
                </div>
              </div>

              <form
                className="composer"
                onSubmit={(event) => event.preventDefault()}
              >
                <textarea
                  aria-label="Mensaje para NARA"
                  placeholder={
                    coreConnected
                      ? "El chat se habilitará al conectar Ollama..."
                      : "Inicia el núcleo local para continuar..."
                  }
                  rows={2}
                  disabled
                />
                <button
                  type="submit"
                  disabled
                  aria-label="Enviar mensaje"
                  title="Núcleo todavía no conectado"
                >
                  <Send size={19} />
                </button>
              </form>
            </section>
          ) : (
            <section className="placeholder-view">
              <div className="placeholder-icon">
                <ActiveIcon size={30} strokeWidth={1.6} />
              </div>
              <p className="assistant-name">MÓDULO PREPARADO</p>
              <h2>{currentSection.label}</h2>
              <p>{currentSection.description}</p>
              <span>Su funcionalidad se habilitará progresivamente.</span>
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
            <strong>Sin conexión</strong>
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
            <p>NARA aún no puede realizar acciones sobre el equipo.</p>
          </div>
        </div>
      </aside>
    </div>
  );
}

export default App;