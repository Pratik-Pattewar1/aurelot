import { describe, expect, it } from "vitest";

import {
  decodeContext,
  encodeContext,
  oauthDestination,
  oauthErrorCode,
  OAUTH_ERRORS,
  parseStartParams,
  sessionMethods,
} from "../oauth";

const b64url = (o: object) => btoa(JSON.stringify(o)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

describe("Google OAuth start parameters", () => {
  it("accepts only user/admin and signin/register; never owner", () => {
    expect(parseStartParams(new URLSearchParams("type=admin&mode=register"))).toEqual({ type: "admin", mode: "register", next: "/marketplace" });
    expect(parseStartParams(new URLSearchParams("type=owner&mode=register"))).toBeNull();
    expect(parseStartParams(new URLSearchParams("type=user&mode=login"))).toBeNull();
  });
  it("sanitises the return path (no open redirect)", () => {
    expect(parseStartParams(new URLSearchParams("type=user&mode=signin&next=//evil.example"))?.next).toBe("/marketplace");
    expect(parseStartParams(new URLSearchParams("type=user&mode=signin&next=/auctions/1"))?.next).toBe("/auctions/1");
  });
  it("a tampered context cookie falls back safely", () => {
    const ctx = { type: "user" as const, mode: "signin" as const, next: "/auctions/9" };
    expect(decodeContext(encodeContext(ctx))).toEqual(ctx);
    expect(decodeContext(encodeURIComponent(JSON.stringify({ type: "owner", mode: "signin" })))).toBeNull();
    expect(decodeContext("%7Bnot-json")).toBeNull();
    expect(decodeContext(encodeURIComponent(JSON.stringify({ type: "user", mode: "signin", next: "https://x.example" })))?.next).toBe("/marketplace");
  });
});

describe("destination comes from the trusted role", () => {
  it("routes owner, admin and user", () => {
    expect(oauthDestination("owner", "/auctions/1")).toBe("/owner");
    expect(oauthDestination("admin", "/auctions/1")).toBe("/admin");
    expect(oauthDestination("bidder", "/marketplace")).toBe("/marketplace");
    expect(oauthDestination("bidder", "/auctions/1")).toBe("/auctions/1");
  });
});

describe("error mapping", () => {
  it("maps backend and provider failures to messages", () => {
    expect(oauthErrorCode({ apiCode: "role_mismatch_user" })).toBe("role_mismatch_user");
    expect(oauthErrorCode({ apiCode: "role_mismatch_admin" })).toBe("role_mismatch_admin");
    expect(oauthErrorCode({ apiCode: "account_suspended" })).toBe("suspended");
    expect(oauthErrorCode({ providerError: "server_error", description: "User is banned" })).toBe("suspended");
    expect(oauthErrorCode({ providerError: "access_denied" })).toBe("oauth_cancelled");
    expect(oauthErrorCode({ apiCode: "oauth_intent_expired" })).toBe("oauth_expired");
    expect(oauthErrorCode({ description: "invalid flow state" })).toBe("oauth_failed");
    for (const c of ["role_mismatch_user", "role_mismatch_admin", "oauth_cancelled", "oauth_expired", "oauth_failed", "suspended"])
      expect(OAUTH_ERRORS[c]).toBeTruthy();
  });
});

describe("session method detection", () => {
  it("reads amr without trusting anything else", () => {
    expect(sessionMethods(`h.${b64url({ amr: [{ method: "oauth", timestamp: 1 }] })}.s`)).toEqual(["oauth"]);
    expect(sessionMethods(`h.${b64url({ amr: [{ method: "password" }] })}.s`)).toEqual(["password"]);
    expect(sessionMethods("garbage")).toEqual([]);
  });
});

describe("re-authentication and recovery helpers", async () => {
  const { isRecentRecovery } = await import("../oauth");
  it("reauth start ignores the account type (keeps the account's own role)", () => {
    expect(parseStartParams(new URLSearchParams("mode=reauth&type=admin&next=/account?delete=confirm")))
      .toEqual({ type: "user", mode: "reauth", next: "/account?delete=confirm" });
    expect(oauthErrorCode({ apiCode: "reauth_wrong_account" })).toBe("reauth_wrong_account");
  });
  it("the reset page accepts only a fresh recovery session", () => {
    const now = 2_000_000;
    const tok = (method: string, ts: number) => `h.${b64url({ amr: [{ method, timestamp: ts }] })}.s`;
    expect(isRecentRecovery(tok("recovery", now - 60), now)).toBe(true);
    expect(isRecentRecovery(tok("otp", now - 60), now)).toBe(true);
    expect(isRecentRecovery(tok("recovery", now - 3600), now)).toBe(false);
    expect(isRecentRecovery(tok("password", now - 5), now)).toBe(false);
    expect(isRecentRecovery(tok("oauth", now - 5), now)).toBe(false);
  });
  it("every email-link error has a message", () => {
    for (const c of ["link_invalid", "email_not_confirmed", "account_deleted", "reauth_wrong_account"]) expect(OAUTH_ERRORS[c]).toBeTruthy();
  });
});
