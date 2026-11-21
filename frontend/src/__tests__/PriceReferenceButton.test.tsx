import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PriceReferenceButton } from "../pricing/PriceReferenceButton";

describe("PriceReferenceButton (F4.1)", () => {
  it("stores the priced BoQ with project name and year and reports the counts", async () => {
    const save = vi.fn().mockResolvedValue({ source_id: "REF:x", added: 222, unchanged: 0, skipped_without_price_or_text: 27 });
    render(<PriceReferenceButton projectId="p" defaultLabel="StBALV23040" save={save} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Als Preisreferenz übernehmen" }));
    const year = screen.getByLabelText("Jahr der Preise");
    await user.clear(year);
    await user.type(year, "2023");
    await user.click(screen.getByRole("button", { name: "Übernehmen" }));
    expect(save).toHaveBeenCalledWith("p", "StBALV23040", 2023);
    expect(await screen.findByRole("status")).toHaveTextContent("222 neue Positionen, 27 ohne Preis/Text übersprungen");
  });

  it("validates the year in German", async () => {
    const save = vi.fn();
    render(<PriceReferenceButton projectId="p" defaultLabel="X1" save={save} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Als Preisreferenz übernehmen" }));
    const year = screen.getByLabelText("Jahr der Preise");
    await user.clear(year);
    await user.type(year, "18");
    await user.click(screen.getByRole("button", { name: "Übernehmen" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Jahr zwischen 1990 und 2100");
    expect(save).not.toHaveBeenCalled();
  });
});
