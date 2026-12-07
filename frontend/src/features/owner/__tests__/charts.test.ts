import { describe, expect, it } from "vitest";

import { ticks } from "../charts";

describe("chart axis ticks", () => {
  it("uses nice steps that cover the maximum", () => {
    expect(ticks(27)).toEqual([0, 10, 20, 30]);
    expect(ticks(200)).toEqual([0, 50, 100, 150, 200]);
    expect(ticks(3)).toEqual([0, 1, 2, 3]);
  });
  it("never divides by zero on empty data", () => {
    expect(ticks(0)).toEqual([0, 1]);
  });
});
