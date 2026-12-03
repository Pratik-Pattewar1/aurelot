import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/browser", () => ({ authedApi: async () => ({}) }));
const { roleMismatch } = await import("../account-type");

describe("sign-in option must match the trusted role", () => {
  it("rejects a User signing in through the Admin option", () => {
    expect(roleMismatch("admin", "bidder")).toMatch(/User account/);
  });
  it("rejects an Admin signing in through the User option", () => {
    expect(roleMismatch("user", "admin")).toMatch(/Admin account/);
  });
  it("accepts matching options and lets the Owner use either", () => {
    expect(roleMismatch("user", "bidder")).toBeNull();
    expect(roleMismatch("admin", "admin")).toBeNull();
    expect(roleMismatch("user", "owner")).toBeNull();
    expect(roleMismatch("admin", "owner")).toBeNull();
  });
});
