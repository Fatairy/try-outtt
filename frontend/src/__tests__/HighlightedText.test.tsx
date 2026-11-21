import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HighlightedText } from "../components/HighlightedText";

describe("HighlightedText", () => {
  it("marks the quoted passage", () => {
    const { container } = render(
      <p>
        <HighlightedText text="Aushub Boden der Klasse 3 bis 4" quote="Boden der Klasse 3" />
      </p>,
    );
    const marks = container.querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks[0]).toHaveTextContent("Boden der Klasse 3");
    expect(container).toHaveTextContent("Aushub Boden der Klasse 3 bis 4");
  });

  it("shows plain text when the quote is not found", () => {
    const { container } = render(
      <p>
        <HighlightedText text="Aushub Boden" quote="Ganz anderer Text" />
      </p>,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent("Aushub Boden");
  });

  it("shows plain text without a quote", () => {
    const { container, rerender } = render(
      <p>
        <HighlightedText text="Aushub Boden" />
      </p>,
    );
    expect(container.querySelector("mark")).toBeNull();
    rerender(
      <p>
        <HighlightedText text="Aushub Boden" quote="" />
      </p>,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent("Aushub Boden");
  });
});
