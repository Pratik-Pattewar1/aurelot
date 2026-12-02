import { describe, expect, it } from "vitest";

import { cacheActionForAuthEvent } from "../auth-cache";

describe("cacheActionForAuthEvent (regression: pages stuck on loading skeletons)", () => {
  it("never clears when Supabase restores the same session on page load", () => {
    expect(cacheActionForAuthEvent("INITIAL_SESSION", undefined, "u1")).toBe("none");
    expect(cacheActionForAuthEvent("SIGNED_IN", undefined, "u1")).toBe("none");
    expect(cacheActionForAuthEvent("SIGNED_IN", "u1", "u1")).toBe("none");
    expect(cacheActionForAuthEvent("TOKEN_REFRESHED", "u1", "u1")).toBe("none");
  });

  it("clears private data on sign-out", () => {
    expect(cacheActionForAuthEvent("SIGNED_OUT", "u1", null)).toBe("clear");
  });

  it("resets (refetches) when a different user signs in", () => {
    expect(cacheActionForAuthEvent("SIGNED_IN", "u1", "u2")).toBe("reset");
    expect(cacheActionForAuthEvent("SIGNED_IN", null, "u2")).toBe("reset");
  });
});
