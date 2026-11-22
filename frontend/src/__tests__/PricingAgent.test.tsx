import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PricingPanel } from "../pricing/PricingPanel";

afterEach(() => vi.unstubAllGlobals());

describe("KI-Abgleich (Claude Haiku 5.5)", () => {
  it("runs the agent and reports matches, proposals and cost", async () => {
    const run = { considered_items: 114, matched_items: 9, proposals: 3, calls: 6, cached_items: 0, cost_eur: "0.0236",
      max_eur: "1.00", stopped_by_cap: false, discarded_batches: 0, model: "claude-haiku-5-5" };
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      new Response(JSON.stringify(String(url).endsWith("/agent-run") ? run : {}), { status: 200 })));
    render(<PricingPanel projectId="p" create={vi.fn()} load={vi.fn()} loadRecipes={vi.fn().mockResolvedValue([])}
      loadMaterials={vi.fn().mockResolvedValue([])} />);
    await userEvent.setup().click(screen.getByRole("button", { name: /KI-Abgleich starten/ }));
    expect(await screen.findByText(/9 Zuordnungen, 3 Vorschläge/)).toHaveTextContent("Kosten 0,02 € von max. 1,00 €");
  });
});
