import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PricingApiError } from "../pricing/api";
import { ProjectDetailsCard } from "../pricing/ProjectDetailsCard";
import { syntheticDetails } from "./pricingFixtures";

describe("ProjectDetailsCard", () => {
  it("labels every mock field as Demodaten and source fields as Aus dem LV", async () => {
    render(<ProjectDetailsCard projectId="synthetic-project" load={vi.fn().mockResolvedValue(syntheticDetails())} />);
    expect(await screen.findByText("[PROJEKT_004]")).toBeInTheDocument();
    expect(screen.getAllByText("Demodaten")).toHaveLength(2);
    expect(screen.getByText("Aus dem LV")).toBeInTheDocument();
    expect(screen.getByText(/2 Felder enthalten Demodaten/)).toBeInTheDocument();
    expect(screen.getByText(/fließen nicht in Ort, Umfang oder Preisannahmen ein/)).toBeInTheDocument();
  });

  it("saves user edits, which then override the source value and show it for reference", async () => {
    const save = vi.fn().mockResolvedValue(
      syntheticDetails({
        name: { value: "Kanalsanierung Nord", provenance: "user", locator: "GAEB/PrjInfo/LblPrj", source_value: "[PROJEKT_004]" },
      }),
    );
    render(
      <ProjectDetailsCard projectId="synthetic-project" load={vi.fn().mockResolvedValue(syntheticDetails())} save={save} />,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Bearbeiten" }));
    // Mock values are not prefilled as real input.
    expect(screen.getByLabelText("Auftraggeber")).toHaveValue("");
    const name = screen.getByLabelText("Projektname");
    await user.clear(name);
    await user.type(name, "Kanalsanierung Nord");
    await user.click(screen.getByRole("button", { name: "Speichern" }));

    expect(save).toHaveBeenCalledWith("synthetic-project", {
      name: "Kanalsanierung Nord",
      client: null,
      description: null,
    });
    expect(await screen.findByText("Kanalsanierung Nord")).toBeInTheDocument();
    expect(screen.getByText("Eigene Angabe")).toBeInTheDocument();
    expect(screen.getByText("Im LV: [PROJEKT_004]")).toBeInTheDocument();
  });

  it("shows the German validation message from the server", async () => {
    const save = vi.fn().mockRejectedValue(new PricingApiError("Projektname darf höchstens 200 Zeichen lang sein.", false));
    render(
      <ProjectDetailsCard projectId="synthetic-project" load={vi.fn().mockResolvedValue(syntheticDetails())} save={save} />,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Bearbeiten" }));
    await user.type(screen.getByLabelText("Auftraggeber"), "X");
    await user.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("höchstens 200 Zeichen");
  });

  it("explains when the details service is not mounted instead of inventing values", async () => {
    const load = vi.fn().mockRejectedValue(new PricingApiError("Projektinformationen sind noch nicht verfügbar.", true));
    render(<ProjectDetailsCard projectId="synthetic-project" load={load} />);
    expect(await screen.findByText(/noch nicht verfügbar/)).toBeInTheDocument();
    expect(screen.queryByText("Demodaten")).not.toBeInTheDocument();
  });
});
