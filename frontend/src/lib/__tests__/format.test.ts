import { describe, expect, it } from "vitest";

import { formatMoney, isoToLocalInput, localInputToIso, paiseToRupeesInput, rupeesToPaise } from "../format";

describe("rupeesToPaise", () => {
  it.each([
    ["2500", 250000],
    ["2,500", 250000],
    ["₹ 2,500.5", 250050],
    ["2500.05", 250005],
    ["0.01", 1],
    ["0", 0],
    ["1234567.89", 123456789],
  ])("%s -> %d paise", (input, expected) => {
    expect(rupeesToPaise(input)).toBe(expected);
  });

  it("returns null for blank input", () => {
    expect(rupeesToPaise("")).toBeNull();
    expect(rupeesToPaise("   ")).toBeNull();
  });

  it.each(["abc", "-5", "1.234", "1e5", "12.", ".5", "Infinity"])("rejects %s", (input) => {
    expect(rupeesToPaise(input)).toBeNaN();
  });

  it("has no floating point drift (0.1 + 0.2 class of bugs)", () => {
    expect(rupeesToPaise("19.99")).toBe(1999);
    expect(rupeesToPaise("1.15")).toBe(115);
  });
});

describe("paiseToRupeesInput", () => {
  it.each([[250000, "2500"], [250050, "2500.50"], [250005, "2500.05"], [1, "0.01"], [null, ""]])(
    "%s -> %s", (paise, expected) => {
      expect(paiseToRupeesInput(paise)).toBe(expected);
    },
  );

  it("round-trips with rupeesToPaise", () => {
    for (const paise of [0, 1, 99, 100, 123456789, 250050]) {
      expect(rupeesToPaise(paiseToRupeesInput(paise))).toBe(paise);
    }
  });
});

describe("datetime-local conversion", () => {
  it("round-trips at minute precision in the local timezone", () => {
    const iso = "2026-12-24T18:30:00.000Z";
    expect(localInputToIso(isoToLocalInput(iso))).toBe(iso);
  });

  it("rejects empty or invalid values", () => {
    expect(localInputToIso("")).toBeNull();
    expect(localInputToIso("not-a-date")).toBeNull();
  });
});

describe("formatMoney", () => {
  it("formats paise as Indian rupees", () => {
    expect(formatMoney(250000)).toBe("₹2,500");
    expect(formatMoney(12345678900)).toBe("₹12,34,56,789");
  });
});
