import { useEffect, useState } from "react";
import { getProjectDetails, PricingApiError, updateProjectDetails } from "./api";
import type { DetailField, ProjectDetails, Provenance } from "./contracts";

const fieldLabels: Record<DetailField, string> = {
  name: "Projektname",
  client: "Auftraggeber",
  description: "Beschreibung",
};

export const provenanceLabels: Record<Provenance, string> = {
  user: "Eigene Angabe",
  source: "Aus dem LV",
  mock: "Demodaten",
};

const order: DetailField[] = ["name", "client", "description"];

export function ProvenanceBadge({ provenance }: { provenance: Provenance }) {
  return (
    <span
      className={`provenance-badge ${provenance}`}
      title={
        provenance === "mock"
          ? "Platzhalter für die Präsentation – kein echter Wert. Bitte ergänzen."
          : provenance === "source"
            ? "Aus der hochgeladenen Datei übernommen"
            : "Vom Nutzer eingegeben"
      }
    >
      {provenanceLabels[provenance]}
    </span>
  );
}

interface Props {
  projectId: string;
  /** Lets tests and callers inject the loader; defaults to the real endpoint. */
  load?: (projectId: string) => Promise<ProjectDetails>;
  save?: typeof updateProjectDetails;
}

export function ProjectDetailsCard({ projectId, load = getProjectDetails, save = updateProjectDetails }: Props) {
  const [details, setDetails] = useState<ProjectDetails | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<DetailField, string>>({ name: "", client: "", description: "" });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    setDetails(null);
    setUnavailable(null);
    setError(null);
    setEditing(false);
    load(projectId)
      .then((loaded) => active && setDetails(loaded))
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof PricingApiError && cause.unavailable) setUnavailable(cause.message);
        else setError(cause instanceof Error ? cause.message : "Projektinformationen konnten nicht geladen werden.");
      });
    return () => {
      active = false;
    };
  }, [projectId, load]);

  function startEdit() {
    if (!details) return;
    // Mock values are not prefilled as if they were real; the user starts from an empty field.
    setDraft({
      name: details.fields.name.provenance === "mock" ? "" : details.fields.name.value,
      client: details.fields.client.provenance === "mock" ? "" : details.fields.client.value,
      description: details.fields.description.provenance === "mock" ? "" : details.fields.description.value,
    });
    setEditing(true);
    setError(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!details) return;
    setSaving(true);
    setError(null);
    try {
      const update: Partial<Record<DetailField, string | null>> = {};
      for (const field of order) {
        const current = details.fields[field];
        const value = draft[field].trim();
        const unchanged = current.provenance !== "mock" && value === current.value;
        if (!unchanged) update[field] = value === "" ? null : value;
      }
      const saved = await save(projectId, update);
      // Ignore a late answer for a project that is no longer shown.
      if (saved.project_id === projectId) {
        setDetails(saved);
        setEditing(false);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Speichern fehlgeschlagen.");
    } finally {
      setSaving(false);
    }
  }

  const mockCount = details ? order.filter((field) => details.fields[field].provenance === "mock").length : 0;

  return (
    <section className="details-card" aria-labelledby="project-details-heading">
      <div className="section-heading">
        <div>
          <span className="step-label">Projekt</span>
          <h2 id="project-details-heading">Projektinformationen</h2>
        </div>
        {details && !editing && (
          <button type="button" className="secondary-button" onClick={startEdit}>
            Bearbeiten
          </button>
        )}
      </div>

      {unavailable && <p className="field-hint">{unavailable}</p>}
      {!details && !unavailable && !error && <p className="field-hint">Wird geladen …</p>}
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}

      {details && !editing && (
        <>
          {mockCount > 0 && (
            <p className="info-banner">
              {mockCount === 1 ? "Ein Feld enthält" : `${mockCount} Felder enthalten`} Demodaten, weil die Datei
              keine Angabe enthält. Demodaten dienen nur der Darstellung und fließen nicht in Ort, Umfang oder
              Preisannahmen ein.
            </p>
          )}
          <dl className="details-grid">
            {order.map((field) => {
              const value = details.fields[field];
              return (
                <div key={field} className={`details-field${field === "description" ? " wide" : ""}`}>
                  <dt className="details-field-label">
                    {fieldLabels[field]} <ProvenanceBadge provenance={value.provenance} />
                  </dt>
                  <dd className="details-field-value" style={{ margin: 0 }}>
                    {value.value}
                  </dd>
                  {value.provenance === "user" && value.source_value && (
                    <span className="details-source">Im LV: {value.source_value}</span>
                  )}
                </div>
              );
            })}
          </dl>
        </>
      )}

      {details && editing && (
        <form onSubmit={submit}>
          <div className="details-grid">
            {order.map((field) => {
              const value = details.fields[field];
              const id = `detail-${field}`;
              const placeholder =
                value.provenance === "mock"
                  ? `Leer lassen für Demodaten (${value.value})`
                  : value.source_value
                    ? `Leer lassen für den LV-Wert (${value.source_value})`
                    : "";
              return (
                <div key={field} className={`details-field${field === "description" ? " wide" : ""}`}>
                  <label htmlFor={id} className="details-field-label">
                    {fieldLabels[field]}
                  </label>
                  {field === "description" ? (
                    <textarea
                      id={id}
                      maxLength={2000}
                      value={draft[field]}
                      placeholder={placeholder}
                      onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
                    />
                  ) : (
                    <input
                      id={id}
                      maxLength={200}
                      value={draft[field]}
                      placeholder={placeholder}
                      onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
                    />
                  )}
                </div>
              );
            })}
          </div>
          <p className="field-hint" style={{ marginTop: 12 }}>
            Eigene Angaben haben Vorrang vor Werten aus dem LV. Ein leeres Feld stellt den LV-Wert bzw. die
            Demodaten wieder her.
          </p>
          <div className="details-actions">
            <button type="button" className="text-button" onClick={() => setEditing(false)} disabled={saving}>
              Abbrechen
            </button>
            <button type="submit" className="primary-button" disabled={saving}>
              {saving ? "Wird gespeichert …" : "Speichern"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
