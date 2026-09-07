import "./App.css";

function App() {
  return (
    <main className="nara-app">
      <section className="welcome-panel" aria-labelledby="nara-title">
        <div className="status-badge">
          <span className="status-dot" aria-hidden="true" />
          Interfaz activa
        </div>

        <div className="nara-symbol" aria-hidden="true">
          N
        </div>

        <p className="eyebrow">ASISTENTE PERSONAL LOCAL</p>

        <h1 id="nara-title">NARA</h1>

        <p className="description">
          La primera interfaz está funcionando. El núcleo inteligente todavía
          no se encuentra conectado.
        </p>

        <p className="phase-label">Fase 0 · Base del sistema</p>
      </section>
    </main>
  );
}

export default App;