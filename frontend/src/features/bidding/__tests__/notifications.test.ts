import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/env", () => ({ env: { apiUrl: "http://api.test", supabaseUrl: "http://sb.test", supabasePublishableKey: "pk" } }));

const { describeNotification } = await import("../components/notification-bell");

const base = { id: "1", read_at: null, created_at: "2026-12-03T10:00:00Z" };

describe("owner AI quota notifications", () => {
  it("describes a warning threshold with real numbers", () => {
    expect(describeNotification({ ...base, type: "ai.quota_threshold", payload: { provider: "groq", threshold: 85, used: 850, limit: 1000 } } as never))
      .toBe("GroqCloud has used 85% of its daily request limit (850/1000)");
  });
  it("describes exhaustion and the fallback", () => {
    expect(describeNotification({ ...base, type: "ai.quota_threshold", payload: { provider: "gemini", threshold: 100, used: 50, limit: 50 } } as never))
      .toContain("Gemini has reached its daily request limit (50/50)");
  });
});
