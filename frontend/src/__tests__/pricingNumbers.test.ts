import { describe, expect, it } from "vitest";
import { fractionToPercentText, parseGermanNumber, percentToFraction } from "../pricing/numbers";

describe("German pricing numbers", () => {
  it("parses German numbers exactly and rejects the English decimal point", () => {
    expect(parseGermanNumber("1.000")).toBe("1000");
    expect(parseGermanNumber("1.234,50")).toBe("1234.5");
    expect(parseGermanNumber("12,5")).toBe("12.5");
    expect(parseGermanNumber("1.5")).toBeNull();
    expect(parseGermanNumber("abc")).toBeNull();
  });

  it("converts percent without floating-point noise in both directions", () => {
    expect(percentToFraction("7")).toBe("0.07");
    expect(percentToFraction("0,07")).toBe("0.0007");
    expect(percentToFraction("99,99")).toBe("0.9999");
    expect(percentToFraction("1,1")).toBe("0.011");
    expect(percentToFraction("1.000")).toBe("10");
    expect(fractionToPercentText("0.29")).toBe("29");
    expect(fractionToPercentText("0.07")).toBe("7");
    expect(fractionToPercentText("0.57")).toBe("57");
    expect(fractionToPercentText("0.035")).toBe("3,5");
  });
});
