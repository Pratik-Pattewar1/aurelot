import { describe, expect, it } from "vitest";

import { isGuestOnly, requiresSignIn } from "../route-access";

describe("route access (proxy redirects)", () => {
  it("keeps browsing public, including auction detail", () => {
    for (const path of ["/", "/marketplace", "/auctions/0b5f0a9e-1111-4222-8333-444455556666", "/privacy"]) {
      expect(requiresSignIn(path)).toBe(false);
    }
  });

  it("requires sign-in for private areas", () => {
    for (const path of ["/my-bids", "/notifications", "/account", "/admin", "/admin/auctions/new", "/admin/analytics", "/owner"]) {
      expect(requiresSignIn(path)).toBe(true);
    }
  });

  it("matches whole path segments only", () => {
    expect(requiresSignIn("/administrator")).toBe(false);
    expect(requiresSignIn("/my-bids-public")).toBe(false);
    expect(requiresSignIn("/owners")).toBe(false);
  });

  it("sends signed-in users away from login and register only", () => {
    expect(isGuestOnly("/login")).toBe(true);
    expect(isGuestOnly("/register")).toBe(true);
    expect(isGuestOnly("/forgot-password")).toBe(false);
    expect(isGuestOnly("/marketplace")).toBe(false);
  });
});
