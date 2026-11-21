import { afterEach, describe, expect, it, vi } from "vitest";
import { createEstimate, getProjectDetails, PricingApiError } from "../pricing/api";

const request = {
  base_period: null, future_years: 0, annual_escalation: "0", company_margin: "0.1",
  risk_allowance: "0.05", overhead: "0", region: null, recipe_version: null,
};

afterEach(() => vi.unstubAllGlobals());

describe("pricing api errors", () => {
  it("treats FastAPI's English 'Not Found' (route not mounted) as unavailable with a German message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Not Found" }), { status: 404 })));
    const error = await createEstimate("p", request).catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(PricingApiError);
    expect((error as PricingApiError).unavailable).toBe(true);
    expect((error as PricingApiError).message).toMatch(/noch nicht verfügbar/);
  });

  it("passes German server details through as a normal error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Projekt nicht gefunden." }), { status: 404 })));
    const error = (await getProjectDetails("p").catch((cause: unknown) => cause)) as PricingApiError;
    expect(error.unavailable).toBe(false);
    expect(error.message).toBe("Projekt nicht gefunden.");
  });
});
