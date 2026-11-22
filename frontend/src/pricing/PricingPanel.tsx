import { Fragment, useEffect, useMemo, useState } from "react";
import { formatCurrency, formatDecimal } from "../format";
import {
  createEstimate,
  forgetEstimate,
  getEstimate,
  acceptAgentProposal,
  getAgentResults,
  getRecipes,
  listMaterials,
  runAgent,
  type AgentDecision,
  type AgentRunResult,
  PricingApiError,
  recalledEstimate,
  rememberEstimate,
  saveRecipes,
} from "./api";
import { fractionToPercentText, percentToFraction } from "./numbers";
import { RecipeEditor } from "./RecipeEditor";
import type { CostBasis, CostRecipe, Estimate, EstimateItem, EstimateRequest, ItemStatus, MaterialGroup, MaterialOption, Scenario, TitleTotal } from "./contracts";

/* ---------- Labels ---------- */
export const statusLabels: Record<ItemStatus, string> = {
  estimated: "Kalkuliert",
  manual_cost: "Manuelle Kosten",
  benchmark_only: "Nur Marktvergleich",
  needs_review: "Prüfung nötig",
  not_priced: "Nicht bepreist",
  excluded: "Ausgeschlossen",
};

export const costBasisLabels: Record<CostBasis, string> = {
  material_supply: "Materialkosten (Einkauf)",
  direct_cost: "Direkte Kosten",
  installed_selling_rate: "Einbaupreis-Vergleich (Verkaufspreis)",
  planning_benchmark: "Planungskennwert",
  unknown: "Unbekannte Kostenbasis",
};

/* ---------- Input handling ---------- */
export interface AssumptionInput {
  futureYears: string;
  escalation: string;
  margin: string;
  risk: string;
  overhead: string;
  confirmCommonDate: boolean;
}

export const defaultAssumptions: AssumptionInput = {
  futureYears: "0",
  escalation: "0",
  margin: "",
  risk: "",
  overhead: "0",
  confirmCommonDate: false,
};

type Errors = Partial<Record<Exclude<keyof AssumptionInput, "confirmCommonDate">, string>>;

export { percentToFraction } from "./numbers";

/** Validates the form; returns German messages per field or the API request. */
export function validateAssumptions(input: AssumptionInput): { errors: Errors; request: EstimateRequest | null } {
  const errors: Errors = {};
  const years = input.futureYears.trim();
  if (!/^\d{1,2}$/.test(years) || Number(years) > 50) {
    errors.futureYears = "Bitte eine ganze Zahl von 0 bis 50 Jahren eingeben.";
  }
  const escalation = percentToFraction(input.escalation);
  if (escalation === null) errors.escalation = "Bitte einen Prozentwert mit Komma eingeben, z. B. 3 oder 2,5.";
  else if (Number(escalation) <= -1) errors.escalation = "Die Preissteigerung muss größer als −100 % sein.";
  else if (Number(escalation) > 1) errors.escalation = "Höchstens 100 % pro Jahr.";

  const margin = percentToFraction(input.margin);
  if (input.margin.trim() === "") errors.margin = "Bitte die gewünschte Gewinnmarge eingeben.";
  else if (margin === null) errors.margin = "Bitte einen Prozentwert eingeben, z. B. 10.";
  else if (Number(margin) < 0 || Number(margin) >= 1) errors.margin = "Die Marge muss mindestens 0 % und unter 100 % liegen.";

  const risk = percentToFraction(input.risk);
  if (input.risk.trim() === "") errors.risk = "Bitte den Risikozuschlag eingeben (0 ist erlaubt).";
  else if (risk === null) errors.risk = "Bitte einen Prozentwert eingeben, z. B. 5.";
  else if (Number(risk) < 0) errors.risk = "Der Risikozuschlag darf nicht negativ sein.";
  else if (Number(risk) > 10) errors.risk = "Höchstens 1.000 %.";

  const overheadText = input.overhead.trim() === "" ? "0" : input.overhead;
  const overhead = percentToFraction(overheadText);
  if (overhead === null) errors.overhead = "Bitte einen Prozentwert eingeben, z. B. 0 oder 12.";
  else if (Number(overhead) < 0) errors.overhead = "Gemeinkosten dürfen nicht negativ sein.";
  else if (Number(overhead) > 10) errors.overhead = "Höchstens 1.000 %.";

  if (Object.keys(errors).length > 0) return { errors, request: null };
  return {
    errors,
    request: {
      base_period: null,
      future_years: Number(years),
      annual_escalation: escalation!,
      company_margin: margin!,
      risk_allowance: risk!,
      overhead: overhead!,
      region: null,
      recipe_version: null,
      confirm_common_date: input.confirmCommonDate,
    },
  };
}


export const evidenceLevelLabels: Record<MaterialGroup["evidence_level"], string> = {
  single: "Einzelwert",
  small_sample: "Kleine Stichprobe (2 Werte)",
  range: "Spanne aus mehreren Anbietern",
};

/* ---------- Small views ---------- */
function BenchmarkBlock({ estimate }: { estimate: Estimate }) {
  const coverage = estimate.benchmark_coverage!;
  const totals = estimate.benchmark_totals ?? { lower: null, optimal: null, upper: null };
  const excluded = estimate.excluded_sources ?? [];
  return (
    <section className="benchmark-block" aria-labelledby="benchmark-heading">
      <div className="result-header" style={{ marginBottom: 8 }}>
        <div>
          <span className="step-label">Marktvergleich</span>
          <h3 id="benchmark-heading">Vergleichspreise aus Vorprojekten (Einbaupreise, netto)</h3>
        </div>
        <span className={`total-kind ${coverage.total_kind === "complete_total" ? "complete" : "partial"}`}>
          {coverage.matched_items} von {coverage.active_items} Positionen
        </span>
      </div>
      {coverage.matched_items === 0 ? (
        <p className="info-banner">
          Für keine Position wurde ein vergleichbarer Einbaupreis gefunden (gleiche Einheit, gleiche Kennzahlen wie
          DN, ähnlicher Text). Es werden keine Preise geschätzt.
        </p>
      ) : (
        <div className="scenario-cards">
          <div className="scenario-card">
            <span>Unterer Wert aus Vorprojekten</span>
            <strong>{formatCurrency(totals.lower)}</strong>
          </div>
          <div className="scenario-card">
            <span>Median aus Vorprojekten</span>
            <strong>{formatCurrency(totals.optimal)}</strong>
          </div>
          <div className="scenario-card">
            <span>Oberer Wert aus Vorprojekten</span>
            <strong>{formatCurrency(totals.upper)}</strong>
          </div>
        </div>
      )}
      <p className="field-hint" style={{ marginTop: 10 }}>
        Teilsumme über {coverage.matched_items} Positionen aus {coverage.source_projects}{" "}
        {coverage.source_projects === 1 ? "Vorprojekt" : "Vorprojekten"} ({coverage.pool_size} geprüfte
        Einbaupreise im Katalog). Verkaufspreise enthalten bereits Gemeinkosten, Risiko und Gewinn: keine weitere
        Marge, keine Hochrechnung (Preisstand unbekannt), Prüfstatus „ready“ – nicht freigegeben. Kein Ersatz für die
        Angebotskalkulation.
      </p>
      {excluded.length > 0 && (
        <p className="partial-notice" style={{ marginTop: 8 }}>
          Ausgeschlossen:{" "}
          {excluded
            .map((source) => `${source.source_id} – ${source.reason} (${formatDecimal(String(source.share * 100), 0)} % der Texte)`)
            .join("; ")}
          . Die Preise desselben Projekts werden nicht als Vergleich verwendet.
        </p>
      )}
    </section>
  );
}

function TitleTable({ titles }: { titles: TitleTotal[] }) {
  return (
    <details className="document-remarks" open>
      <summary>Summen je Titel ({titles.length})</summary>
      <div className="table-scroll" style={{ marginTop: 10 }}>
        <table>
          <thead>
            <tr>
              <th>Titel</th>
              <th className="number-cell">Unten</th>
              <th className="number-cell">Median</th>
              <th className="number-cell">Oben</th>
              <th className="number-cell">Bepreist / offen</th>
            </tr>
          </thead>
          <tbody>
            {titles.map((title) => (
              <tr key={title.node_id}>
                <td>
                  {title.oz && <span className="oz-cell">{title.oz} </span>}
                  {title.name}
                </td>
                <td className="number-cell">{formatCurrency(title.totals.lower)}</td>
                <td className="number-cell">
                  <strong>{formatCurrency(title.totals.optimal)}</strong>
                </td>
                <td className="number-cell">{formatCurrency(title.totals.upper)}</td>
                <td className="number-cell">
                  {title.priced_items} / {title.unresolved_items}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function MaterialGroupTable({ groups }: { groups: MaterialGroup[] }) {
  return (
    <details className="document-remarks" open>
      <summary>Materialgruppen und Belege ({groups.length})</summary>
      <div className="table-scroll" style={{ marginTop: 10 }}>
        <table>
          <thead>
            <tr>
              <th>Materialgruppe</th>
              <th>Kostenbasis</th>
              <th className="number-cell">Quellen</th>
              <th className="number-cell">Anbieter</th>
              <th className="number-cell">Min / Median / Max</th>
              <th>Belegqualität</th>
              <th>Basisdatum</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((group) => (
              <tr key={group.key}>
                <td>
                  {group.label}
                  {group.unit ? <span className="details-source"> je {group.unit}</span> : null}
                </td>
                <td>
                  <span className={`basis-chip ${group.cost_basis}`}>{costBasisLabels[group.cost_basis]}</span>
                </td>
                <td className="number-cell">{group.observation_count}</td>
                <td className="number-cell">{group.supplier_count}</td>
                <td className="number-cell">
                  {group.evidence_level === "single"
                    ? formatCurrency(group.prices.optimal)
                    : `${formatCurrency(group.prices.lower)} / ${formatCurrency(group.prices.optimal)} / ${formatCurrency(group.prices.upper)}`}
                </td>
                <td>{evidenceLevelLabels[group.evidence_level]}</td>
                <td>
                  {group.base_date ?? "unbekannt"}
                  {group.date_treatment && <div className="details-source">{group.date_treatment}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Triplet({ value, label }: { value: Scenario | null; label: string }) {
  if (!value) return null;
  return (
    <div>
      <h4>{label}</h4>
      <div className="price-triplet">
        <div>
          <span>Unten </span>
          {formatCurrency(value.lower)}
        </div>
        <div>
          <span>Median </span>
          <strong>{formatCurrency(value.optimal)}</strong>
        </div>
        <div>
          <span>Oben </span>
          {formatCurrency(value.upper)}
        </div>
      </div>
    </div>
  );
}

interface EditorProps {
  agent?: AgentDecision | null;
  onAcceptProposal?: () => Promise<void>;
  recipe: CostRecipe | null;
  materials: MaterialOption[];
  onSaveRecipe: (recipe: CostRecipe | null) => Promise<void>;
  editorAvailable: boolean;
}

function AgentProposal({ decision, onAccept }: { decision: AgentDecision; onAccept?: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recipe = decision.recipe;
  if (!recipe) return null;
  return (
    <div className="agent-proposal">
      <h4>KI-Vorschlag für einen Kostenansatz (Claude Haiku 5.5, unbestätigt)</h4>
      <ul>
        {recipe.materials.map((material) => (
          <li key={material.row_id}>
            {material.consumption.replace(".", ",")} {material.unit} je LV-Einheit · {material.text}
            {material.unit_note && <div className="review-error">{material.unit_note}</div>}
          </li>
        ))}
        {recipe.labour_hours_per_unit && (
          <li>
            {recipe.labour_hours_per_unit.replace(".", ",")} h je LV-Einheit · {recipe.labour_text}
          </li>
        )}
      </ul>
      {recipe.reason && <p className="field-hint">Begründung: {recipe.reason}</p>}
      <p className="field-hint">
        Preise kommen aus der Datenbank, gerechnet wird im Code. Mit der Übernahme bestätigen Sie Verbrauch,
        Stunden, die verwendeten Einzelwerte und dass Gerät und Transport enthalten sind.
      </p>
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}
      {onAccept && (
        <button
          type="button"
          className="primary-button"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              await onAccept();
            } catch (cause) {
              setError(cause instanceof Error ? cause.message : "Übernahme fehlgeschlagen.");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Wird übernommen …" : "KI-Vorschlag übernehmen"}
        </button>
      )}
    </div>
  );
}

function ItemDetails({ item, recipe, materials, onSaveRecipe, editorAvailable, agent, onAcceptProposal }: { item: EstimateItem } & EditorProps) {
  return (
    <div className="item-details">
      {agent?.recipe && !recipe && <AgentProposal decision={agent} onAccept={onAcceptProposal} />}
      {editorAvailable && item.status !== "excluded" && (
        <RecipeEditor
          key={`${item.item_id}-${recipe ? "r" : "n"}`}
          itemId={item.item_id}
          itemUnit={item.unit}
          recipe={recipe}
          materials={materials}
          onSave={onSaveRecipe}
        />
      )}
      {item.point_only && (
        <p className="field-hint">
          <strong>Einzelwert:</strong> nur ein bestätigter Wert – keine beobachtete Marktspanne.
        </p>
      )}
      <Triplet value={item.material_cost} label="Materialkosten je Einheit (Einkauf)" />
      <Triplet value={item.bid_unit_price} label="Kalkulierter Angebots-EP (inkl. Gemeinkosten, Risiko, Marge)" />
      <Triplet value={item.installed_benchmark} label="Einbaupreis-Vergleich je Einheit (Verkaufspreise, ohne weitere Marge)" />
      <div>
        <h4>
          Belege · {item.observation_count} {item.observation_count === 1 ? "Beobachtung" : "Beobachtungen"} von{" "}
          {item.supplier_count} {item.supplier_count === 1 ? "Anbieter" : "Anbietern"}
        </h4>
        {item.evidence.length === 0 ? (
          <p className="field-hint">Keine Quellen für diese Position.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Anbieter</th>
                  <th>Kostenbasis</th>
                  <th>Spezifikation</th>
                  <th className="number-cell">Preis</th>
                  <th>Stand</th>
                  <th>Abgerufen</th>
                  <th>Datumsbehandlung</th>
                </tr>
              </thead>
              <tbody>
                {item.evidence.map((evidence) => (
                  <tr key={evidence.observation_id}>
                    <td>
                      {evidence.source_url ? (
                        <a href={evidence.source_url} target="_blank" rel="noreferrer noopener">
                          {evidence.supplier ?? "Quelle"}
                        </a>
                      ) : (
                        (evidence.supplier ?? "—")
                      )}
                      {evidence.locator && <div className="details-source">{evidence.locator}</div>}
                    </td>
                    <td>
                      <span className={`basis-chip ${evidence.cost_basis}`}>{costBasisLabels[evidence.cost_basis]}</span>
                    </td>
                    <td>{evidence.specification ?? "—"}</td>
                    <td className="number-cell">
                      {formatCurrency(evidence.price)}
                      {evidence.unit ? ` / ${evidence.unit}` : ""}
                    </td>
                    <td>{evidence.effective_date ?? "unbekannt"}</td>
                    <td>{evidence.retrieval_date ?? "—"}</td>
                    <td>{evidence.date_treatment ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {item.assumptions.length > 0 && (
        <div>
          <h4>Annahmen</h4>
          <ul>
            {item.assumptions.map((assumption) => (
              <li key={assumption}>{assumption}</li>
            ))}
          </ul>
        </div>
      )}
      {item.missing.length > 0 && (
        <div>
          <h4>Fehlende Angaben</h4>
          <ul>
            {item.missing.map((missing) => (
              <li key={missing}>{missing}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function NumberField(props: {
  id: keyof AssumptionInput;
  label: string;
  unit: string;
  hint: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}) {
  const inputId = `assumption-${props.id}`;
  return (
    <div className={`form-field${props.error ? " invalid" : ""}`}>
      <label htmlFor={inputId}>{props.label}</label>
      <div className="input-wrap">
        <input
          id={inputId}
          inputMode="decimal"
          maxLength={9}
          value={props.value}
          aria-invalid={Boolean(props.error)}
          aria-describedby={`${inputId}-hint`}
          onChange={(event) => props.onChange(event.target.value)}
        />
        <span className="unit">{props.unit}</span>
      </div>
      {props.error ? (
        <p className="field-error" id={`${inputId}-hint`}>
          {props.error}
        </p>
      ) : (
        <span className="hint" id={`${inputId}-hint`}>
          {props.hint}
        </span>
      )}
    </div>
  );
}

/* ---------- Panel ---------- */
interface Props {
  projectId: string;
  create?: typeof createEstimate;
  load?: typeof getEstimate;
  loadRecipes?: typeof getRecipes;
  loadMaterials?: typeof listMaterials;
  storeRecipes?: typeof saveRecipes;
}

export function PricingPanel({
  projectId,
  create = createEstimate,
  load = getEstimate,
  loadRecipes = getRecipes,
  loadMaterials = listMaterials,
  storeRecipes = saveRecipes,
}: Props) {
  const [input, setInput] = useState<AssumptionInput>(defaultAssumptions);
  const [errors, setErrors] = useState<Errors>({});
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const [openItem, setOpenItem] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "priced" | "unresolved">("all");
  const [recipes, setRecipes] = useState<CostRecipe[]>([]);
  const [materials, setMaterials] = useState<MaterialOption[]>([]);
  const [editorAvailable, setEditorAvailable] = useState(false);
  const [recipesChanged, setRecipesChanged] = useState(false);
  const [agentResults, setAgentResults] = useState<Record<string, AgentDecision>>({});
  const [agentRun, setAgentRun] = useState<AgentRunResult | null>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const [agentError, setAgentError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getAgentResults(projectId)
      .then((results) => active && setAgentResults(results))
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [projectId]);

  async function startAgent() {
    setAgentBusy(true);
    setAgentError(null);
    try {
      setAgentRun(await runAgent(projectId));
      setAgentResults(await getAgentResults(projectId));
      setRecipesChanged(true);
    } catch (cause) {
      setAgentError(cause instanceof Error ? cause.message : "Der KI-Abgleich ist fehlgeschlagen.");
    } finally {
      setAgentBusy(false);
    }
  }

  async function acceptProposal(itemId: string) {
    await acceptAgentProposal(projectId, itemId);
    setRecipes(await loadRecipes(projectId));
    setRecipesChanged(true);
  }

  useEffect(() => {
    let active = true;
    setRecipes([]);
    setEditorAvailable(false);
    Promise.all([loadRecipes(projectId), loadMaterials()])
      .then(([loadedRecipes, loadedMaterials]) => {
        if (!active) return;
        setRecipes(loadedRecipes);
        setMaterials(loadedMaterials);
        setEditorAvailable(true);
      })
      .catch(() => active && setEditorAvailable(false));
    return () => {
      active = false;
    };
  }, [projectId, loadRecipes, loadMaterials]);

  async function handleSaveRecipe(itemId: string, recipe: CostRecipe | null) {
    const next = [...recipes.filter((existing) => existing.item_id !== itemId), ...(recipe ? [recipe] : [])];
    setRecipes(await storeRecipes(projectId, next));
    setRecipesChanged(true);
  }

  // Reload the last saved estimate of this project unchanged.
  useEffect(() => {
    let active = true;
    setEstimate(null);
    setError(null);
    setUnavailable(null);
    const saved = recalledEstimate(projectId);
    if (!saved) return;
    load(projectId, saved)
      .then((loaded) => {
        if (!active) return;
        setEstimate(loaded);
        setInput({
          futureYears: String(loaded.assumptions.future_years),
          escalation: fractionToPercentText(loaded.assumptions.annual_escalation),
          margin: fractionToPercentText(loaded.assumptions.company_margin),
          risk: fractionToPercentText(loaded.assumptions.risk_allowance),
          overhead: fractionToPercentText(loaded.assumptions.overhead),
          confirmCommonDate: Boolean(loaded.assumptions.confirm_common_date),
        });
      })
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof PricingApiError && cause.unavailable) setUnavailable(cause.message);
        else if (cause instanceof PricingApiError && cause.notFound) forgetEstimate(projectId);
        else setError("Die gespeicherte Kalkulation konnte gerade nicht geladen werden. Bitte später erneut öffnen.");
      });
    return () => {
      active = false;
    };
  }, [projectId, load]);

  async function calculate(event: React.FormEvent) {
    event.preventDefault();
    const { errors: found, request } = validateAssumptions(input);
    setErrors(found);
    if (!request) return;
    setBusy(true);
    setError(null);
    try {
      const result = await create(projectId, request);
      setEstimate(result);
      setUnavailable(null);
      setRecipesChanged(false);
      rememberEstimate(projectId, result.estimate_id);
    } catch (cause) {
      if (cause instanceof PricingApiError && cause.unavailable) setUnavailable(cause.message);
      else setError(cause instanceof Error ? cause.message : "Die Berechnung ist fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  const set = (key: keyof AssumptionInput) => (value: string) => setInput({ ...input, [key]: value });

  const unresolvedStatuses: ItemStatus[] = ["needs_review", "not_priced", "benchmark_only"];
  const visibleItems = useMemo(() => {
    if (!estimate) return [];
    if (statusFilter === "priced") return estimate.items.filter((item) => item.bid_total !== null);
    if (statusFilter === "unresolved") return estimate.items.filter((item) => unresolvedStatuses.includes(item.status));
    return estimate.items;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [estimate, statusFilter]);

  const coverage = estimate?.coverage;
  const pointOnly = estimate
    ? estimate.coverage.priced_items > 0 && estimate.coverage.fixed_assumption_items === estimate.coverage.priced_items
    : false;
  const itemCoverage =
    coverage && coverage.active_items > 0
      ? formatDecimal(String((coverage.priced_items / coverage.active_items) * 100), 1) + " %"
      : "—";

  return (
    <div className="pricing-layout">
      <form className="pricing-panel assumptions-form" onSubmit={calculate} noValidate aria-labelledby="assumptions-heading">
        <div>
          <span className="step-label">Annahmen</span>
          <h2 id="assumptions-heading">Kalkulationsannahmen</h2>
        </div>
        <NumberField
          id="futureYears"
          label="Zeitraum bis zur Ausführung"
          unit="Jahre"
          hint="Ganze Jahre ab dem Basisdatum (0–50)."
          value={input.futureYears}
          error={errors.futureYears}
          onChange={set("futureYears")}
        />
        <NumberField
          id="escalation"
          label="Annahme zur jährlichen Preissteigerung"
          unit="% p. a."
          hint="Ihre Annahme, keine amtliche Prognose."
          value={input.escalation}
          error={errors.escalation}
          onChange={set("escalation")}
        />
        <NumberField
          id="overhead"
          label="Gemeinkosten (optional)"
          unit="%"
          hint="Auf die direkten Kosten. Leer = 0 %."
          value={input.overhead}
          error={errors.overhead}
          onChange={set("overhead")}
        />
        <NumberField
          id="risk"
          label="Risikozuschlag"
          unit="%"
          hint="Auf Kosten inkl. Gemeinkosten."
          value={input.risk}
          error={errors.risk}
          onChange={set("risk")}
        />
        <NumberField
          id="margin"
          label="Gewinnmarge vom Netto-Angebot"
          unit="%"
          hint="Anteil am Angebotspreis, nicht Aufschlag auf Kosten."
          value={input.margin}
          error={errors.margin}
          onChange={set("margin")}
        />
        <label className="checkbox-field">
          <input
            type="checkbox"
            checked={input.confirmCommonDate}
            onChange={(event) => setInput({ ...input, confirmCommonDate: event.target.checked })}
          />
          <span>Unterschiedliche Preisstände als gemeinsamen Stichtag bestätigen (keine Indexanpassung)</span>
        </label>
        <button type="submit" className="primary-button" disabled={busy}>
          {busy ? "Wird berechnet …" : estimate ? "Neu berechnen" : "Preise berechnen"}
        </button>
        <p className="field-hint">Jede Berechnung wird gespeichert; frühere Ergebnisse bleiben unverändert.</p>
      </form>

      <section className="pricing-panel" aria-labelledby="pricing-result-heading">
        <div className="result-header">
          <div>
            <span className="step-label">Ergebnis</span>
            <h2 id="pricing-result-heading">Preiskalkulation (netto)</h2>
          </div>
          {estimate && (
            <span className={`total-kind ${estimate.total_kind === "complete_total" ? "complete" : "partial"}`}>
              {estimate.total_kind === "complete_total" ? "Vollständige Kalkulation" : "Teilsumme"}
            </span>
          )}
        </div>

        {unavailable && <p className="info-banner">{unavailable}</p>}
        <div className="agent-bar">
          <button type="button" className="secondary-button" disabled={agentBusy} onClick={startAgent}>
            {agentBusy ? "KI-Abgleich läuft … (ca. 1 Minute)" : "KI-Abgleich starten (Claude Haiku 5.5, max. 1 €)"}
          </button>
          <span className="field-hint">
            Die KI ordnet Positionen gleichwertigen Datenbankzeilen zu und schlägt Kostenansätze vor. Sie nennt keine
            Preise; Zitate werden geprüft.
          </span>
          {agentRun && (
            <span className="saved-note" role="status">
              {agentRun.matched_items} Zuordnungen, {agentRun.proposals} Vorschläge · {agentRun.calls} Aufrufe,{" "}
              {agentRun.cached_items} aus dem Cache · Kosten {formatCurrency(agentRun.cost_eur)} von max.{" "}
              {formatCurrency(agentRun.max_eur)}
              {agentRun.stopped_by_cap ? " · Kostengrenze erreicht, Teilergebnis" : ""}
            </span>
          )}
          {agentError && (
            <span className="review-error" role="alert">
              {agentError}
            </span>
          )}
        </div>
        {recipesChanged && (
          <p className="info-banner" role="status">
            Kostenansatz gespeichert. Bitte <strong>Neu berechnen</strong>, um ihn in die Kalkulation zu übernehmen.
          </p>
        )}
        {error && (
          <div className="error-banner" role="alert">
            <strong>Berechnung nicht möglich</strong>
            <span>{error}</span>
          </div>
        )}

        {!estimate && !unavailable && !error && (
          <p className="empty-state">
            Annahmen links eintragen und <strong>Preise berechnen</strong> wählen. Berechnet wird nur aus
            hinterlegten Quellen; fehlende Kosten bleiben offen.
          </p>
        )}

        {estimate && coverage && (
          <>
            {estimate.total_kind === "partial_subtotal" && (
              <p className="partial-notice" style={{ marginTop: 0 }}>
                Teilsumme: {coverage.unresolved_items} von {coverage.active_items} aktiven Positionen sind nicht
                bepreist. Die Summe wird nicht hochgerechnet.
              </p>
            )}
            {pointOnly && (
              <p className="info-banner">
                Festwerte: alle bepreisten Positionen beruhen auf bestätigten Einzelwerten oder manuellen Kosten –
                keine beobachtete Marktspanne.
              </p>
            )}
            <div className="scenario-cards">
              <div className="scenario-card">
                <span>Unterer Preis</span>
                <strong>{formatCurrency(estimate.totals.lower)}</strong>
                <small>Niedrigste Vergleichswerte</small>
              </div>
              <div className="scenario-card primary">
                <span>Empfohlener Preis auf Medianbasis</span>
                <strong>{formatCurrency(estimate.totals.optimal)}</strong>
                <small>Median der Vergleichswerte</small>
              </div>
              <div className="scenario-card">
                <span>Oberer Preis</span>
                <strong>{formatCurrency(estimate.totals.upper)}</strong>
                <small>Höchste Vergleichswerte</small>
              </div>
            </div>

            <p className="field-hint" style={{ margin: "4px 0 0" }}>
              Angebotskalkulation aus Kostenansätzen (Material, Lohn, Gerät) mit Ihren Zuschlägen.
            </p>

            <div className="coverage-grid">
              <div className="metric">
                <span>Aktive Positionen</span>
                <strong>{coverage.active_items}</strong>
              </div>
              <div className="metric">
                <span>Bepreist</span>
                <strong>{coverage.priced_items}</strong>
              </div>
              <div className="metric">
                <span>Offen</span>
                <strong>{coverage.unresolved_items}</strong>
              </div>
              <div className="metric">
                <span>Abdeckung (Positionen)</span>
                <strong>{itemCoverage}</strong>
              </div>
              <div className="metric">
                <span>Mit Preisspanne / Festwert</span>
                <strong>
                  {coverage.range_evidence_items} / {coverage.fixed_assumption_items}
                </strong>
              </div>
            </div>

            <p className="saved-note">
              Gespeichert am {new Date(estimate.created_at).toLocaleString("de-DE")} · {estimate.assumptions.future_years}{" "}
              Jahre · Steigerung {fractionToPercentText(estimate.assumptions.annual_escalation)} % p. a. · Gemeinkosten{" "}
              {fractionToPercentText(estimate.assumptions.overhead)} % · Risiko{" "}
              {fractionToPercentText(estimate.assumptions.risk_allowance)} % · Marge{" "}
              {fractionToPercentText(estimate.assumptions.company_margin)} %
              {estimate.assumptions.base_date ? ` · Basisdatum ${estimate.assumptions.base_date}` : ""}
            </p>

            {estimate.benchmark_coverage && <BenchmarkBlock estimate={estimate} />}

            {estimate.material_groups && estimate.material_groups.length > 0 && (
              <MaterialGroupTable groups={estimate.material_groups} />
            )}
            {estimate.titles && estimate.titles.length > 0 && <TitleTable titles={estimate.titles} />}

            <div className="table-tools" style={{ marginTop: 18 }}>
              <label className="type-filter">
                <span>Positionen</span>
                <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)}>
                  <option value="all">Alle ({estimate.items.length})</option>
                  <option value="priced">Bepreist</option>
                  <option value="unresolved">Offen / Prüfung nötig</option>
                </select>
              </label>
              <div className="legend">
                <span className="basis-chip material_supply">Materialkosten</span>
                <span className="basis-chip installed_selling_rate">Einbaupreis-Vergleich</span>
                <span className="basis-chip bid">Kalkulierter Angebotspreis</span>
              </div>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>OZ</th>
                    <th>Kurztext</th>
                    <th className="number-cell">Menge</th>
                    <th>Status</th>
                    <th className="number-cell">EP Median</th>
                    <th className="number-cell">GP Median</th>
                    <th className="number-cell">Vergleich EP</th>
                    <th>
                      <span className="visually-hidden">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visibleItems.map((item) => (
                    <Fragment key={item.item_id}>
                      <tr>
                        <td className="oz-cell">{item.oz}</td>
                        <td className="description-cell">{item.short_text}</td>
                        <td className="number-cell">
                          {formatDecimal(item.quantity)} {item.unit ?? ""}
                        </td>
                        <td>
                          <span className={`status-chip ${item.status}`}>{statusLabels[item.status]}</span>
                          {item.point_only && <span className="status-chip"> Einzelwert</span>}
                        </td>
                        <td className="number-cell">{formatCurrency(item.bid_unit_price?.optimal ?? null)}</td>
                        <td className="number-cell">{formatCurrency(item.bid_total?.optimal ?? null)}</td>
                        <td className="number-cell">{formatCurrency(item.installed_benchmark?.optimal ?? null)}</td>
                        <td>
                          <button
                            type="button"
                            className="expander"
                            aria-expanded={openItem === item.item_id}
                            aria-label={`${openItem === item.item_id ? "Details schließen" : "Details"} zu OZ ${item.oz}`}
                            onClick={() => setOpenItem(openItem === item.item_id ? null : item.item_id)}
                          >
                            {openItem === item.item_id ? "Schließen" : "Details"}
                          </button>
                        </td>
                      </tr>
                      {openItem === item.item_id && (
                        <tr>
                          <td colSpan={8}>
                            <ItemDetails
                              item={item}
                              recipe={recipes.find((recipe) => recipe.item_id === item.item_id) ?? null}
                              materials={materials}
                              editorAvailable={editorAvailable}
                              onSaveRecipe={(recipe) => handleSaveRecipe(item.item_id, recipe)}
                              agent={agentResults[item.item_id] ?? null}
                              onAcceptProposal={() => acceptProposal(item.item_id)}
                            />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
