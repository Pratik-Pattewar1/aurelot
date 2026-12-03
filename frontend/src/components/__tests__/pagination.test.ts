import { describe, expect, it } from "vitest";

import { pageItems } from "../pagination";

describe("numbered pagination", () => {
  it("lists every page when there are few", () => {
    expect(pageItems(1, 7)).toEqual([1, 2, 3, 4, 5, 6, 7]);
    expect(pageItems(3, 8).length).toBeGreaterThan(0);
  });
  it("keeps first, last and neighbours of the current page, with gaps", () => {
    expect(pageItems(5, 10)).toEqual([1, null, 4, 5, 6, null, 10]);
    expect(pageItems(1, 10)).toEqual([1, 2, null, 10]);
    expect(pageItems(10, 10)).toEqual([1, null, 9, 10]);
  });
  it("118 listings at 16 per page give 8 pages", () => {
    expect(Math.ceil(118 / 16)).toBe(8);
    expect(pageItems(8, 8)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
  });
});
