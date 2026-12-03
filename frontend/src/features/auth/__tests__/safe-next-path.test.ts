import { describe, expect, it } from "vitest";

import { safeNextPath } from "../safe-next-path";

describe("safeNextPath (post-login return URL)", () => {
  it("keeps internal destinations, including query strings", () => {
    expect(safeNextPath("/auctions/abc")).toBe("/auctions/abc");
    expect(safeNextPath("/marketplace?status=live")).toBe("/marketplace?status=live");
  });

  it.each([
    null, "", "https://evil.example", "//evil.example", "/\\evil.example", "\\\\evil.example",
    "/\t/evil.example", "/\n/evil.example", "javascript:alert(1)", "evil.example",
  ])("rejects %j", (bad) => {
    expect(safeNextPath(bad)).toBe("/marketplace");
  });
});
