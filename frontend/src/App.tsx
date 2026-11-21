import { useState } from "react";
import { deleteProject, uploadBoq } from "./api";
import { BoqExplorer } from "./components/BoqExplorer";
import { FindingsPanel } from "./components/FindingsPanel";
import { ImportLogPanel } from "./components/ImportLogPanel";
import { UploadPanel } from "./components/UploadPanel";
import { formatExchangePhase } from "./format";
import type { AnalysisResult } from "./types";

export default function App() {
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<"findings" | "boq">("findings");
  const [focusItemId, setFocusItemId] = useState<string | null>(null);
  const [focusQuote, setFocusQuote] = useState("");
  const [focusRevision, setFocusRevision] = useState(0);
  const [deleting, setDeleting] = useState(false);

  async function handleUpload(file: File) {
    setBusy(true);
    setError(null);
    try {
      const analysis = await uploadBoq(file);
      setResult(analysis);
      setActiveView("findings");
      setFocusItemId(null);
      setFocusQuote("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Der Import ist fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  function jumpToItem(itemId: string, quote: string) {
    setFocusItemId(itemId);
    setFocusQuote(quote);
    setFocusRevision((revision) => revision + 1);
    setActiveView("boq");
  }

  async function handleDelete() {
    if (!result) return;
    if (!window.confirm("Projekt, Analyse und gespeicherten Upload endgültig löschen?")) return;
    setDeleting(true);
    setError(null);
    try {
      await deleteProject(result.project.id);
      setResult(null);
      setFocusItemId(null);
      setActiveView("findings");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Das Projekt konnte nicht gelöscht werden.");
    } finally {
      setDeleting(false);
    }
  }

  const uploadPanel = <UploadPanel busy={busy} onUpload={handleUpload} />;

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            M
          </span>
          <div>
            <strong>Mechatum</strong>
            <span>LV-Prüfung für Kalkulator:innen</span>
          </div>
        </div>
        <span className="local-badge">Lokal · Regeln R01–R04</span>
      </header>

      <main>
        <section className="hero">
          <span className="eyebrow">Vom Leistungsverzeichnis zur überprüfbaren Arbeitsliste</span>
          <h1>GAEB hochladen. Formale Fehler finden.</h1>
          <p>
            Struktur, Mengen, Einheiten, Ordnungszahlen und Rechenergebnisse – nachvollziehbar
            geprüft direkt am hochgeladenen LV.
          </p>
        </section>

        {!result ? (
          uploadPanel
        ) : (
          <details className="new-upload">
            <summary>Anderes Leistungsverzeichnis prüfen</summary>
            {uploadPanel}
          </details>
        )}

        {error && (
          <div className="error-banner" role="alert">
            <strong>Import nicht möglich</strong>
            <span>{error}</span>
          </div>
        )}

        {busy && result && (
          <p className="partial-notice" role="status">
            Das vorherige Ergebnis bleibt sichtbar, bis der neue Import abgeschlossen ist.
          </p>
        )}

        {result && (
          <div className="analysis">
            <div className="project-strip">
              <div>
                <span className="step-label">Aktuelles LV</span>
                <strong>{result.project.filename}</strong>
                <span>{formatExchangePhase(result.project.exchange_phase)}</span>
              </div>
              <button className="danger-button" type="button" disabled={deleting} onClick={handleDelete}>
                {deleting ? "Wird gelöscht …" : "Projekt und Upload löschen"}
              </button>
            </div>

            <ImportLogPanel
              log={result.project.import_log}
              remarks={result.project.preliminary_remarks}
            />

            <nav className="view-tabs" aria-label="Analyseansicht">
              <button
                type="button"
                aria-pressed={activeView === "findings"}
                className={activeView === "findings" ? "active" : ""}
                onClick={() => setActiveView("findings")}
              >
                Prüfungsergebnisse <span>{result.findings.length}</span>
              </button>
              <button
                type="button"
                aria-pressed={activeView === "boq"}
                className={activeView === "boq" ? "active" : ""}
                onClick={() => setActiveView("boq")}
              >
                Leistungsverzeichnis <span>{result.items.length}</span>
              </button>
            </nav>

            {activeView === "findings" ? (
              <FindingsPanel
                findings={result.findings}
                nodes={result.nodes}
                items={result.items}
                onJump={jumpToItem}
              />
            ) : (
              <BoqExplorer
                key={focusRevision}
                nodes={result.nodes}
                items={result.items}
                focusItemId={focusItemId}
                focusQuote={focusQuote}
              />
            )}
          </div>
        )}
      </main>

      <footer>
        <span>Milestone 1 · Import und formale Regelprüfung</span>
        <span>Keine Übertragung an ein Sprachmodell in dieser Version.</span>
      </footer>
    </div>
  );
}
