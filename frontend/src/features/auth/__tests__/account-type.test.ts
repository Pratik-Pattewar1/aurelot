import { beforeEach, describe, expect, it, vi } from "vitest";

let impl: (path: string) => Promise<unknown> = async () => ({});
const calls: string[] = [];
vi.mock("@/lib/api/browser", () => ({ authedApi: (path: string) => { calls.push(path); return impl(path); } }));

const { destinationFor } = await import("../account-type");

describe("post-sign-in destination comes from the trusted role, never the chosen tab", () => {
  beforeEach(() => { calls.length = 0; });

  it.each([
    ["owner", "/owner"],
    ["admin", "/admin"],
    ["bidder", "/marketplace"],
  ])("%s without an explicit return URL -> %s", async (role, path) => {
    impl = async () => ({ role });
    await expect(destinationFor("/marketplace", false)).resolves.toEqual({ path, role });
    expect(calls).toEqual(["/me"]);
  });

  it("an explicit return URL (e.g. an auction a visitor opened) is honoured for every role", async () => {
    impl = async () => ({ role: "admin" });
    await expect(destinationFor("/auctions/abc", true)).resolves.toEqual({ path: "/auctions/abc", role: "admin" });
  });

  it("a suspended account surfaces the API error (the form signs out and explains)", async () => {
    impl = () => Promise.reject(Object.assign(new Error("suspended"), { code: "account_suspended" }));
    const outcome = await destinationFor("/marketplace", false).then(() => "resolved", (e: { code?: string }) => e.code);
    expect(outcome).toBe("account_suspended");
  });
});
