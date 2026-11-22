import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { fractionToPercentText, parseGermanNumber, percentToFraction, toGermanInput } from "../pricing/numbers";
import {
  formatDecimal,
  formatEuro,
  getGroups,
  getPrices,
  getRisk,
  getSkimFindings,
  getStatus,
  reportXlsxUrl,
  getCompany,
  saveCompany,
  saveGroupInputs,
  startAnalysis,
  type GroupInputs,
  type GroupView,
  type Prices,
  type RiskScore,
  type RunStatus,
  type SkimFinding,
} from "./api";
import "./charts.css";
import { ComponentBars } from "./charts/ComponentBars";
import { NegotiationReplay } from "./charts/NegotiationReplay";
import { PriceBand } from "./charts/PriceBand";
import { RiskGauge } from "./charts/RiskGauge";
import { RiskStrip } from "./charts/RiskStrip";

const POLL_MS = 1500;

const PHASES: Record<string, string> = {
  rules: "Regelprüfung",
  sort: "Sortierung",
  group: "Gruppenbildung",
  skim: "Textprüfung",
  evidence: "Belege",
  negotiate: "Verhandlung",
  followers: "Folgepositionen",
  portfolio: "Portfolio",
  risk: "Risikobewertung",
  done: "Fertig",
};

const STATUS_LABELS: Record<string, string> = {
  priced: "bepreist",
  partial: "teilweise",
  no_evidence: "keine Belege",
  excluded: "nicht im Gesamtbetrag",
};

const OUTCOME_LABELS: Record<string, string> = {
  agreement: "Einigung",
  holds: "Beharrung",
  point: "Punktwert",
  cap: "Begrenzt",
};

const SIDE_LABELS: Record<string, string> = { seller: "Bieter", buyer: "Auftraggeber", both: "beide" };

const SEVERITY_LABELS: Record<string, string> = { high: "hoch", medium: "mittel", low: "niedrig" };

function errorText(cause: unknown, fallback: string): string {
  return cause instanceof Error ? cause.message : fallback;
}

function formatDate(value: string | null): string {
  if (!value) return "ohne Datum";
  const [y, m, d] = value.split("-");
  return d && m && y ? `${d}.${m}.${y}` : value;
}

interface AnalysisData {
  groups: GroupView[];
  prices: Prices;
  risk: RiskScore[];
  findings: SkimFinding[];
}

export function AnalysisPanel({ projectId, pollMs = POLL_MS }: { projectId: string; pollMs?: number }) {
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [data, setData] = useState<AnalysisData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const loadResults = useCallback(async () => {
    try {
      const [groups, prices, risk, findings] = await Promise.all([
        getGroups(projectId),
        getPrices(projectId),
        getRisk(projectId),
        getSkimFindings(projectId),
      ]);
      setData({ groups, prices, risk, findings });
    } catch (cause) {
      setError(errorText(cause, "Die Ergebnisse konnten nicht geladen werden."));
    }
  }, [projectId]);

  // Initial status: shows an earlier run of this project, if any.
  useEffect(() => {
    let active = true;
    getStatus(projectId)
      .then((current) => active && setStatus(current))
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [projectId]);

  // "idle" = no run in this server session; saved results of an earlier run are still loaded.
  const running = status !== null && status.phase !== "done" && status.phase !== "idle" && !status.error;
  const finished = status !== null && (status.phase === "done" || status.phase === "idle");

  useEffect(() => {
    if (!running) return;
    let active = true;
    const timer = window.setTimeout(() => {
      getStatus(projectId)
        .then((current) => active && setStatus(current))
        .catch((cause) => {
          if (!active) return;
          setError(errorText(cause, "Der Status konnte nicht abgefragt werden."));
          setStatus((current) => (current ? { ...current, error: current.error ?? "Statusabfrage fehlgeschlagen." } : current));
        });
    }, pollMs);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [running, status, projectId, pollMs]);

  useEffect(() => {
    if (finished) void loadResults();
  }, [finished, loadResults]);

  async function handleStart() {
    setStarting(true);
    setError(null);
    setData(null);
    try {
      setStatus(await startAnalysis(projectId));
    } catch (cause) {
      setError(errorText(cause, "Die Analyse konnte nicht gestartet werden."));
    } finally {
      setStarting(false);
    }
  }

  return (
    <section className="analysis-panel" aria-label="Risiko & Preisband">
      <div className="analysis-run">
        <button type="button" className="primary-button" disabled={starting || running} onClick={handleStart}>
          Analyse starten
        </button>
        {status && <RunStatusView status={status} />}
        {error && (
          <p className="error-banner" role="alert">
            {error}
          </p>
        )}
      </div>

      <CompanyForm projectId={projectId} />

      {data && (
        <>
          {/* Story anchors (frontend/src/story/chapters.ts): risiko, gruppieren, verhandeln, bericht. */}
          <div data-story-anchor="risiko">
            <BoqHero prices={data.prices} risk={data.risk} />
          </div>
          <div data-story-anchor="gruppieren">
            <div data-story-anchor="verhandeln">
              <GroupsTable projectId={projectId} groups={data.groups} />
            </div>
          </div>
          <ItemsTable data={data} />
          <FindingsList findings={data.findings} />
          <p data-story-anchor="bericht">
            <a href={reportXlsxUrl(projectId)} download>
              Risikobericht (Excel)
            </a>
          </p>
        </>
      )}
    </section>
  );
}

function RunStatusView({ status }: { status: RunStatus }) {
  return (
    <div className="run-status" role="status">
      <span>
        Phase: <strong data-testid="run-phase">{PHASES[status.phase] ?? status.phase}</strong>
      </span>
      <span>
        Fortschritt: {status.done}/{status.total}
      </span>
      <span>Sprachmodell genutzt: {status.model ? "ja" : "nein"}</span>
      <span>Modellaufrufe: {status.calls}</span>
      <span>
        Tokens: {formatDecimal(String(status.tokens_in), 0)} ein / {formatDecimal(String(status.tokens_out), 0)} aus
      </span>
      <span>Cache-Treffer: {status.cache_hits}</span>
      {status.error && (
        <span className="run-error" role="alert">
          Fehler: {status.error}
        </span>
      )}
    </div>
  );
}

function BoqHero({ prices, risk }: { prices: Prices; risk: RiskScore[] }) {
  const boq = prices.boq;
  const boqRisk = risk.find((r) => r.scope === "boq");
  return (
    <div className="analysis-hero">
      <RiskGauge score={boqRisk ? boqRisk.score : null} />
      {boq ? (
        <div className="analysis-hero__band">
          <PriceBand
            variant="hero"
            label="Preisband LV gesamt"
            low={boq.low}
            fair={boq.fair}
            high={boq.high}
            captions={{ low: "Untere Grenze (Auftraggeber)", fair: "Fairer Preis", high: "Obere Grenze (Bieter)" }}
          />
          <p className="analysis-hero__meta">
            <strong>{boq.complete ? "Vollständige Kalkulation" : "Teilsumme"}</strong>
            {`: ${boq.priced} bepreist, ${boq.unresolved} offen`}
          </p>
        </div>
      ) : (
        <p>Für das LV liegt noch keine Gesamtpreisspanne vor.</p>
      )}
    </div>
  );
}

function GroupsTable({ projectId, groups }: { projectId: string; groups: GroupView[] }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="analysis-groups">
      <h3>Leistungsgruppen</h3>
      <table>
        <thead>
          <tr>
            <th>Gruppe</th>
            <th>Positionen</th>
            <th>EP unten</th>
            <th>EP fair</th>
            <th>EP oben</th>
            <th>Ergebnis</th>
            <th>Fehlt</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {groups.map((view) => {
            const id = view.group.group_id;
            const interval = view.interval;
            return [
              <tr key={id}>
                <td>{view.label}</td>
                <td>{view.members.length}</td>
                {interval ? (
                  <>
                    <td>{formatEuro(interval.low_ep)}</td>
                    <td>{formatEuro(interval.fair_ep)}</td>
                    <td>{formatEuro(interval.high_ep)}</td>
                    <td>{OUTCOME_LABELS[interval.outcome] ?? interval.outcome}</td>
                  </>
                ) : (
                  <td colSpan={4}>keine Belege</td>
                )}
                <td>{view.missing.length > 0 ? view.missing.join("; ") : "–"}</td>
                <td>
                  <button
                    type="button"
                    className="secondary-button"
                    aria-expanded={open === id}
                    onClick={() => setOpen(open === id ? null : id)}
                  >
                    {open === id ? "Schließen" : "Details"}
                  </button>
                </td>
              </tr>,
              open === id && (
                <tr key={`${id}-details`}>
                  <td colSpan={8}>
                    <GroupDetails projectId={projectId} view={view} />
                  </td>
                </tr>
              ),
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}

function GroupDetails({ projectId, view }: { projectId: string; view: GroupView }) {
  const interval = view.interval;
  return (
    <div className="group-details">
      <h4>Positionen</h4>
      <ul>
        {view.members.map((m) => (
          <li key={m.item_id}>
            {m.oz} {m.short_text} – {m.quantity !== null ? formatDecimal(m.quantity, 3) : "Menge unbekannt"} {m.unit ?? ""}
            {m.deviation ? " (weicht ab)" : ""}
          </li>
        ))}
      </ul>

      <h4>Belege</h4>
      {view.evidence && view.evidence.items.length > 0 ? (
        <ul>
          {view.evidence.items.map((e) => (
            <li key={e.evidence_id}>
              {e.label}: {formatEuro(e.value)} / {e.unit} ({formatDate(e.price_date)})
            </li>
          ))}
        </ul>
      ) : (
        <p>keine Belege</p>
      )}
      {view.evidence && view.evidence.missing.length > 0 && <p>Fehlt: {view.evidence.missing.join("; ")}</p>}

      {interval && (
        <div className="group-charts">
          <div>
            <h4>Preisband (EP)</h4>
            <PriceBand label={`Preisband ${view.label}`} low={interval.low_ep} fair={interval.fair_ep} high={interval.high_ep} />
          </div>
          <ComponentBars bounds={interval.component_bounds} />
          <div>
            <h4>Verhandlung</h4>
            <NegotiationReplay interval={interval} />
          </div>
          {(["seller", "buyer"] as const).map((side) =>
            (interval.arguments[side] ?? []).length > 0 ? (
              <div key={side}>
                <h4>Argumente {SIDE_LABELS[side]}</h4>
                <ul>
                  {(interval.arguments[side] ?? []).map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            ) : null,
          )}
        </div>
      )}

      <GroupInputsForm projectId={projectId} view={view} />
    </div>
  );
}

function GroupInputsForm({ projectId, view }: { projectId: string; view: GroupView }) {
  const prefill = view.inputs ?? view.suggested_inputs;
  const id = view.group.group_id;
  const [hours, setHours] = useState(toGermanInput(prefill?.hours_per_unit));
  const [transport, setTransport] = useState(toGermanInput(prefill?.transport_per_unit));
  const [equipment, setEquipment] = useState(toGermanInput(prefill?.equipment_per_unit));
  const [band, setBand] = useState(prefill ? fractionToPercentText(prefill.band) : "");
  const [inflMin, setInflMin] = useState(prefill ? fractionToPercentText(prefill.inflation_min) : "");
  const [inflMax, setInflMax] = useState(prefill ? fractionToPercentText(prefill.inflation_max) : "");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    const optional = (text: string) => (text.trim() === "" ? null : parseGermanNumber(text));
    const values = { hours: optional(hours), transport: optional(transport), equipment: optional(equipment) };
    const fractions = { band: percentToFraction(band), min: percentToFraction(inflMin), max: percentToFraction(inflMax) };
    const bad =
      (hours.trim() !== "" && values.hours === null) ||
      (transport.trim() !== "" && values.transport === null) ||
      (equipment.trim() !== "" && values.equipment === null) ||
      fractions.band === null ||
      fractions.min === null ||
      fractions.max === null;
    if (bad) {
      setMessage("Bitte gültige Zahlen eingeben (z. B. 1,5).");
      return;
    }
    const inputs: GroupInputs = {
      group_id: id,
      materials: prefill?.materials ?? [],
      hourly_rate_ids: prefill?.hourly_rate_ids ?? [],
      hours_per_unit: values.hours,
      transport_per_unit: values.transport,
      equipment_per_unit: values.equipment,
      band: fractions.band!,
      inflation_min: fractions.min!,
      inflation_max: fractions.max!,
    };
    setSaving(true);
    try {
      await saveGroupInputs(projectId, inputs);
      setMessage("Gespeichert – Analyse neu starten");
    } catch (cause) {
      setMessage(errorText(cause, "Speichern fehlgeschlagen."));
    } finally {
      setSaving(false);
    }
  }

  const field = (label: string, value: string, set: (v: string) => void) => (
    <label>
      {label}
      <input type="text" inputMode="decimal" value={value} onChange={(e) => set(e.target.value)} />
    </label>
  );

  return (
    <form className="group-inputs" onSubmit={handleSave} aria-label={`Eingaben ${view.label}`}>
      <h4>Eingaben der Kalkulation</h4>
      {field("Stunden je Einheit", hours, setHours)}
      {field("Transport je Einheit (€)", transport, setTransport)}
      {field("Geräte je Einheit (€)", equipment, setEquipment)}
      {field("Band (%)", band, setBand)}
      {field("Preissteigerung min. (% p. a.)", inflMin, setInflMin)}
      {field("Preissteigerung max. (% p. a.)", inflMax, setInflMax)}
      <button type="submit" className="secondary-button" disabled={saving}>
        Eingaben speichern
      </button>
      {message && <p role="status">{message}</p>}
    </form>
  );
}

function CompanyForm({ projectId }: { projectId: string }) {
  const [overhead, setOverhead] = useState("");
  const [risk, setRisk] = useState("");
  const [margin, setMargin] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  // Prefill with the saved company inputs (zeros when none were saved).
  useEffect(() => {
    let active = true;
    getCompany(projectId)
      .then((saved) => {
        if (!active || !saved) return;
        setOverhead(fractionToPercentText(saved.overhead));
        setRisk(fractionToPercentText(saved.risk));
        setMargin(fractionToPercentText(saved.margin));
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [projectId]);

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    const company = { overhead: percentToFraction(overhead), risk: percentToFraction(risk), margin: percentToFraction(margin) };
    if (company.overhead === null || company.risk === null || company.margin === null) {
      setMessage("Bitte alle Zuschläge als Zahl in Prozent eingeben.");
      return;
    }
    try {
      await saveCompany(projectId, { overhead: company.overhead, risk: company.risk, margin: company.margin });
      setMessage("Gespeichert – Analyse neu starten");
    } catch (cause) {
      setMessage(errorText(cause, "Speichern fehlgeschlagen."));
    }
  }

  return (
    <form className="company-form" onSubmit={handleSave} aria-label="Unternehmenszuschläge">
      <h3>Zuschläge des Unternehmens</h3>
      <label>
        Gemeinkosten (%)
        <input type="text" inputMode="decimal" value={overhead} onChange={(e) => setOverhead(e.target.value)} />
      </label>
      <label>
        Wagnis (%)
        <input type="text" inputMode="decimal" value={risk} onChange={(e) => setRisk(e.target.value)} />
      </label>
      <label>
        Gewinn (%)
        <input type="text" inputMode="decimal" value={margin} onChange={(e) => setMargin(e.target.value)} />
      </label>
      <button type="submit" className="secondary-button">
        Zuschläge speichern
      </button>
      {message && <p role="status">{message}</p>}
    </form>
  );
}

function ItemsTable({ data }: { data: AnalysisData }) {
  const rows = useMemo(() => {
    const members = new Map(data.groups.flatMap((g) => g.members.map((m) => [m.item_id, m] as const)));
    const scores = new Map(data.risk.filter((r) => r.scope === "item").map((r) => [r.ref_id, r.score]));
    return data.prices.items
      .map((price) => ({ price, member: members.get(price.item_id), score: scores.get(price.item_id) ?? null }))
      .sort((a, b) => (b.score ?? -1) - (a.score ?? -1));
  }, [data]);

  const stripCells = useMemo(() => {
    const members = new Map(data.groups.flatMap((g) => g.members.map((m) => [m.item_id, m] as const)));
    const scores = new Map(data.risk.filter((r) => r.scope === "item").map((r) => [r.ref_id, r.score]));
    return data.prices.items.map((p) => ({ id: p.item_id, oz: members.get(p.item_id)?.oz ?? p.item_id, score: scores.get(p.item_id) ?? null }));
  }, [data]);

  return (
    <div className="analysis-items">
      <h3>Positionen</h3>
      <RiskStrip cells={stripCells} />
      <table>
        <thead>
          <tr>
            <th>OZ</th>
            <th>Kurztext</th>
            <th>Status</th>
            <th>EP unten</th>
            <th>EP fair</th>
            <th>EP oben</th>
            <th>GP fair</th>
            <th>Risiko</th>
            <th>Hinweise</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ price, member, score }) => (
            <tr key={price.item_id}>
              <td>{member?.oz ?? price.item_id}</td>
              <td>{member?.short_text ?? ""}</td>
              <td>{STATUS_LABELS[price.status] ?? price.status}</td>
              <td>{formatEuro(price.low_ep)}</td>
              <td>{formatEuro(price.fair_ep)}</td>
              <td>{formatEuro(price.high_ep)}</td>
              <td>{formatEuro(price.fair_gp)}</td>
              <td>{score === null ? "nicht bewertbar" : score}</td>
              <td>{price.missing.length > 0 ? price.missing.join("; ") : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FindingsList({ findings }: { findings: SkimFinding[] }) {
  return (
    <div className="analysis-findings">
      <h3>Hinweise aus der Textprüfung</h3>
      {findings.length === 0 ? (
        <p>Keine Hinweise.</p>
      ) : (
        <ul>
          {findings.map((f, i) => (
            <li key={`${f.check_id}-${i}`}>
              <strong>{f.check_id}</strong> ({SEVERITY_LABELS[f.severity] ?? f.severity}): „{f.quote}“ – {f.reasoning}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
