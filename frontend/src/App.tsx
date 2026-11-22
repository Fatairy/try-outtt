import { useEffect, useState } from "react";
import { deleteProject, getProject, isExcelFile, previewExcel, reviewFinding, uploadBoq } from "./api";
import { forgetEstimate } from "./pricing/api";
import { BoqExplorer } from "./components/BoqExplorer";
import { ExcelMappingPanel } from "./components/ExcelMappingPanel";
import { FindingsPanel } from "./components/FindingsPanel";
import { ImportLogPanel } from "./components/ImportLogPanel";
import { UploadPanel } from "./components/UploadPanel";
import { formatSource } from "./format";
import { PricingPanel } from "./pricing/PricingPanel";
import { AnalysisPanel } from "./analysis/AnalysisPanel";
import { ProjectDetailsCard } from "./pricing/ProjectDetailsCard";
import type { AnalysisResult, ExcelMapping, ExcelPreview, FindingReviewUpdate } from "./types";

/** An Excel file whose columns are being mapped (step 1b). The browser keeps the file. */
interface ExcelSession {
  file: File;
  preview: ExcelPreview;
  /** Mapping of the project that is being corrected; empty for a fresh upload. */
  initialMapping: ExcelMapping | null;
}

const LAST_PROJECT_KEY = "mechatum.lastProject";

function storeLastProject(projectId: string | null) {
  try {
    if (projectId) window.localStorage.setItem(LAST_PROJECT_KEY, projectId);
    else window.localStorage.removeItem(LAST_PROJECT_KEY);
  } catch {
    // Storage may be disabled; the app then simply starts empty after a reload.
  }
}

function lastProject(): string | null {
  try {
    return window.localStorage.getItem(LAST_PROJECT_KEY);
  } catch {
    return null;
  }
}

export default function App() {
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [excelSession, setExcelSession] = useState<ExcelSession | null>(null);
  // The Excel file behind the current result, as long as it is held in the browser.
  const [heldFile, setHeldFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<"findings" | "boq" | "pricing" | "analysis">("findings");
  const [focusItemId, setFocusItemId] = useState<string | null>(null);
  const [focusQuote, setFocusQuote] = useState("");
  const [focusRevision, setFocusRevision] = useState(0);
  const [deleting, setDeleting] = useState(false);

  // After a browser reload, reopen the last project so saved estimates can be shown again.
  useEffect(() => {
    const projectId = lastProject();
    if (!projectId) return;
    let active = true;
    getProject(projectId)
      .then((analysis) => active && setResult((current) => current ?? analysis))
      .catch(() => storeLastProject(null));
    return () => {
      active = false;
    };
  }, []);

  function showResult(analysis: AnalysisResult, source: File | null) {
    storeLastProject(analysis.project.id);
    setResult(analysis);
    setHeldFile(source);
    setExcelSession(null);
    setActiveView("findings");
    setFocusItemId(null);
    setFocusQuote("");
  }

  /** Runs a request while the controls are locked; errors go to the banner. */
  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : fallback);
    } finally {
      setBusy(false);
    }
  }

  const importFailed = "Der Import ist fehlgeschlagen.";

  function handleUpload(file: File) {
    return run(async () => {
      if (isExcelFile(file.name)) {
        const preview = await previewExcel(file);
        setExcelSession({ file, preview, initialMapping: null });
      } else {
        showResult(await uploadBoq(file), null);
      }
    }, importFailed);
  }

  function handleChangeSheet(sheet: string) {
    if (!excelSession) return;
    const { file } = excelSession;
    return run(async () => {
      const preview = await previewExcel(file, sheet);
      setExcelSession({ file, preview, initialMapping: null });
    }, importFailed);
  }

  function handleChangeHeaderRow(row: number) {
    if (!excelSession) return;
    const { file, preview: current } = excelSession;
    return run(async () => {
      const preview = await previewExcel(file, current.mapping.sheet, row);
      setExcelSession({ file, preview, initialMapping: null });
    }, importFailed);
  }

  function handleConfirmMapping(mapping: ExcelMapping) {
    if (!excelSession) return;
    const { file } = excelSession;
    return run(async () => showResult(await uploadBoq(file, mapping), file), importFailed);
  }

  function handleCorrectMapping() {
    const mapping = result?.project.excel_mapping;
    if (!heldFile || !mapping) return;
    const file = heldFile;
    return run(async () => {
      const preview = await previewExcel(file, mapping.sheet, mapping.header_row);
      setExcelSession({ file, preview, initialMapping: mapping });
    }, importFailed);
  }

  function jumpToItem(itemId: string, quote: string) {
    setFocusItemId(itemId);
    setFocusQuote(quote);
    setFocusRevision((revision) => revision + 1);
    setActiveView("boq");
  }

  /** Saves a review and merges the stored result into the current project. Errors go to the card. */
  async function handleReview(findingId: string, update: FindingReviewUpdate) {
    if (!result) return;
    const projectId = result.project.id;
    const stored = await reviewFinding(projectId, findingId, update);
    setResult((current) =>
      current && current.project.id === projectId
        ? { ...current, reviews: { ...current.reviews, [findingId]: stored } }
        : current,
    );
  }

  async function handleDelete() {
    if (!result) return;
    if (!window.confirm("Projekt, Analyse und gespeicherten Upload endgültig löschen?")) return;
    setDeleting(true);
    setError(null);
    try {
      await deleteProject(result.project.id);
      forgetEstimate(result.project.id);
      storeLastProject(null);
      setResult(null);
      setHeldFile(null);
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
        <span className="local-badge">Lokal · Regeln R01–R10 · Preiskalkulation</span>
      </header>

      <main>
        <section className={result ? "hero compact" : "hero"}>
          <span className="eyebrow">Vom Leistungsverzeichnis zur überprüfbaren Arbeitsliste</span>
          <h1>GAEB hochladen. Formale Fehler finden.</h1>
          <p>
            Struktur, Mengen, Einheiten, Ordnungszahlen und Rechenergebnisse – nachvollziehbar
            geprüft direkt am hochgeladenen LV.
          </p>
        </section>

        {excelSession ? (
          <ExcelMappingPanel
            preview={excelSession.preview}
            initialMapping={excelSession.initialMapping}
            busy={busy}
            onChangeSheet={handleChangeSheet}
            onChangeHeaderRow={handleChangeHeaderRow}
            onConfirm={handleConfirmMapping}
            onCancel={() => {
              setExcelSession(null);
              setError(null);
            }}
          />
        ) : !result ? (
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
                <span>{formatSource(result.project)}</span>
              </div>
              <div className="strip-actions">
                {heldFile && result.project.excel_mapping && (
                  <button
                    className="secondary-button"
                    type="button"
                    disabled={busy}
                    onClick={handleCorrectMapping}
                  >
                    Spaltenzuordnung korrigieren
                  </button>
                )}
                <button
                  className="danger-button"
                  type="button"
                  disabled={deleting}
                  onClick={handleDelete}
                >
                  {deleting ? "Wird gelöscht …" : "Projekt und Upload löschen"}
                </button>
              </div>
            </div>

            <ProjectDetailsCard projectId={result.project.id} />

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
              <button
                type="button"
                aria-pressed={activeView === "pricing"}
                className={activeView === "pricing" ? "active" : ""}
                onClick={() => setActiveView("pricing")}
              >
                Preiskalkulation
              </button>
              <button
                type="button"
                aria-pressed={activeView === "analysis"}
                className={activeView === "analysis" ? "active" : ""}
                onClick={() => setActiveView("analysis")}
              >
                Risiko &amp; Preisband
              </button>
            </nav>

            {activeView === "findings" ? (
              <FindingsPanel
                findings={result.findings}
                nodes={result.nodes}
                items={result.items}
                reviews={result.reviews ?? {}}
                onReview={handleReview}
                onJump={jumpToItem}
              />
            ) : activeView === "pricing" ? (
              <PricingPanel key={result.project.id} projectId={result.project.id} />
            ) : activeView === "analysis" ? (
              <AnalysisPanel key={result.project.id} projectId={result.project.id} />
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
        <span>Import GAEB XML, GAEB 90 und Excel · formale Regelprüfung R01–R10 · Preiskalkulation aus hinterlegten Quellen</span>
        <span>Keine Übertragung an ein Sprachmodell in dieser Version.</span>
      </footer>
    </div>
  );
}
