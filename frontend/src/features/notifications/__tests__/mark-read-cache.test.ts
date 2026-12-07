import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/env", () => ({ env: { apiUrl: "http://api.test", supabaseUrl: "http://sb.test", supabasePublishableKey: "pk" } }));

const { markReadInCache } = await import("@/features/bidding/api");

const n = (id: string, read = false) => ({ id, type: "auction.published", payload: {}, read_at: read ? "2026-12-07T09:00:00Z" : null, created_at: "2026-12-07T10:00:00Z" });

function seed() {
  const qc = new QueryClient();
  qc.setQueryData(["notifications"], [n("a"), n("b"), n("c", true)]);
  qc.setQueryData(["notifications", "page", 1, false], { items: [n("a"), n("b"), n("c", true)], total: 3, unread: 2, limit: 20, offset: 0 });
  qc.setQueryData(["notifications", "page", 1, true], { items: [n("a"), n("b")], total: 2, unread: 2, limit: 20, offset: 0 });
  return qc;
}

describe("optimistic read updates", () => {
  it("marks one notification read everywhere it is cached", () => {
    const qc = seed();
    markReadInCache(qc as never, (x) => x.id === "a");
    const bell = qc.getQueryData<ReturnType<typeof n>[]>(["notifications"])!;
    expect(bell.filter((x) => !x.read_at).map((x) => x.id)).toEqual(["b"]);
    const all = qc.getQueryData<{ items: ReturnType<typeof n>[]; total: number; unread: number }>(["notifications", "page", 1, false])!;
    expect([all.total, all.unread]).toEqual([3, 1]);
    const unread = qc.getQueryData<{ items: ReturnType<typeof n>[]; total: number; unread: number }>(["notifications", "page", 1, true])!;
    expect(unread.items.map((x) => x.id)).toEqual(["b"]); // read items leave the Unread view
    expect([unread.total, unread.unread]).toEqual([1, 1]);
  });

  it("keeps an existing read time and never goes below zero", () => {
    const qc = seed();
    markReadInCache(qc as never, () => true);
    markReadInCache(qc as never, () => true);
    const bell = qc.getQueryData<ReturnType<typeof n>[]>(["notifications"])!;
    expect(bell.find((x) => x.id === "c")!.read_at).toBe("2026-12-07T09:00:00Z");
    const all = qc.getQueryData<{ unread: number }>(["notifications", "page", 1, false])!;
    expect(all.unread).toBe(0);
  });
});
