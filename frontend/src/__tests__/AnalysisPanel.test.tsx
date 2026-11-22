import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { formatDecimal, type GroupView, type Prices, type RiskScore, type RunStatus } from "../analysis/api";

// SYNTHETIC test fixtures: invented values, not taken from any real BoQ or catalogue.
const SYNTHETIC_PROJECT = "synthetic-project";

function syntheticStatus(phase: string, done: number): RunStatus {
  return { phase, done, total: 4, calls: 3, tokens_in: 1200, tokens_out: 300, cache_hits: 1, model: "synthetic-model", error: null };
}

const SYNTHETIC_GROUPS: GroupView[] = [
  {
    group: {
      group_id: "synthgroup01",
      domain: "Beton",
      material_family: "Synthetikbeton",
      work_type: "Einbau",
      unit: "m3",
      member_ids: ["syn-i1"],
      representative_id: "syn-i1",
    },
    label: "SYNTHETISCH Betongruppe",
    members: [{ item_id: "syn-i1", oz: "01.01", short_text: "SYNTHETISCH Beton einbauen", quantity: "10", unit: "m3", deviation: false }],
    inputs: null,
    suggested_inputs: {
      group_id: "synthgroup01",
      materials: [{ material_family: "Synthetikbeton", unit: "m3", consumption: "1.05", evidence_ids: ["syn-ev1"] }],
      hours_per_unit: "1.5",
      hourly_rate_ids: ["syn-hr1"],
      transport_per_unit: null,
      equipment_per_unit: null,
      band: "0.1",
      inflation_min: "0",
      inflation_max: "0.03",
    },
    evidence: null,
    interval: null,
    missing: ["Keine Materialpreise"],
  },
];

const SYNTHETIC_PRICES: Prices = {
  items: [
    { item_id: "syn-i1", status: "no_evidence", low_ep: null, high_ep: null, fair_ep: null, low_gp: null, high_gp: null, fair_gp: null, missing: ["Keine Materialpreise"] },
  ],
  titles: [],
  boq: { low: "1234.5", high: "2000", fair: "1500.555", complete: false, priced: 3, unresolved: 1 },
};

const SYNTHETIC_RISK: RiskScore[] = [
  { scope: "item", ref_id: "syn-i1", score: null, parts: {}, value_share: null, value_share_estimated: false, change_order_class: null },
];

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

function mockApi(statusSequence: RunStatus[]) {
  const statuses = [...statusSequence];
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const path = url.replace(`/api/projects/${SYNTHETIC_PROJECT}/analysis`, "");
    if (path === "" && method === "POST") return json(syntheticStatus("rules", 0));
    if (path === "" && method === "GET") return json(statuses.length > 1 ? statuses.shift() : statuses[0]);
    if (path === "/groups") return json(SYNTHETIC_GROUPS);
    if (path === "/prices") return json(SYNTHETIC_PRICES);
    if (path === "/risk") return json(SYNTHETIC_RISK);
    if (path === "/findings") return json([]);
    if (method === "PUT") return json(JSON.parse(String(init?.body)));
    return json({ detail: "unbekannt" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("AnalysisPanel", () => {
  it("starts a run and polls the status until done, then shows BoQ cards with Teilsumme", async () => {
    const fetchMock = mockApi([
      { ...syntheticStatus("rules", 0), phase: "idle" as string, error: "noch nicht gestartet" },
      syntheticStatus("skim", 2),
      syntheticStatus("done", 4),
    ]);
    render(<AnalysisPanel projectId={SYNTHETIC_PROJECT} pollMs={5} />);
    await screen.findByText(/noch nicht gestartet/);
    await userEvent.setup().click(screen.getByRole("button", { name: "Analyse starten" }));

    await waitFor(() => expect(screen.getByTestId("run-phase")).toHaveTextContent("Fertig"));
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true);
    expect(screen.getByText("Fortschritt: 4/4")).toBeInTheDocument();
    expect(screen.getByText("Sprachmodell genutzt: ja")).toBeInTheDocument();

    expect(await screen.findByText("Untere Grenze (Auftraggeber)")).toBeInTheDocument();
    expect(screen.getByText("1.234,50 €")).toBeInTheDocument();
    expect(screen.getByText("1.500,56 €")).toBeInTheDocument();
    expect(screen.getByText("2.000,00 €")).toBeInTheDocument();
    expect(screen.getByText("Teilsumme")).toBeInTheDocument();
    expect(screen.queryByText("Vollständige Kalkulation")).not.toBeInTheDocument();
  });

  it("shows 'keine Belege' for a group without interval and 'nicht bewertbar' for a null risk score", async () => {
    mockApi([syntheticStatus("done", 4)]);
    render(<AnalysisPanel projectId={SYNTHETIC_PROJECT} pollMs={5} />);
    expect(await screen.findByText("SYNTHETISCH Betongruppe")).toBeInTheDocument();
    expect(screen.getAllByText("keine Belege").length).toBeGreaterThan(0);
    expect(screen.getByText("nicht bewertbar")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Risikobericht (Excel)" })).toHaveAttribute(
      "href",
      `/api/projects/${SYNTHETIC_PROJECT}/analysis/report.xlsx`,
    );
  });

  it("sends percent inputs as fractions and keeps prefilled materials", async () => {
    const fetchMock = mockApi([syntheticStatus("done", 4)]);
    const user = userEvent.setup();
    render(<AnalysisPanel projectId={SYNTHETIC_PROJECT} pollMs={5} />);
    await user.click(await screen.findByRole("button", { name: "Details" }));

    const band = screen.getByLabelText("Band (%)");
    expect(band).toHaveValue("10");
    await user.clear(band);
    await user.type(band, "25");
    await user.click(screen.getByRole("button", { name: "Eingaben speichern" }));

    expect(await screen.findByText("Gespeichert – Analyse neu starten")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(call?.[0]).toBe(`/api/projects/${SYNTHETIC_PROJECT}/analysis/groups/synthgroup01/inputs`);
    const body = JSON.parse(String(call?.[1]?.body));
    expect(body.band).toBe("0.25");
    expect(body.inflation_max).toBe("0.03");
    expect(body.hours_per_unit).toBe("1.5");
    expect(body.materials).toEqual(SYNTHETIC_GROUPS[0].suggested_inputs!.materials);
    expect(body.hourly_rate_ids).toEqual(["syn-hr1"]);
  });
});

describe("formatDecimal", () => {
  it("formats decimal strings exactly in German style", () => {
    expect(formatDecimal("1234.565")).toBe("1.234,57");
    expect(formatDecimal("999.995")).toBe("1.000,00");
    expect(formatDecimal("-0.001")).toBe("0,00");
    expect(formatDecimal("1200", 0)).toBe("1.200");
  });
});
