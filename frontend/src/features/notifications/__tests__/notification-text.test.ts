import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/env", () => ({ env: { apiUrl: "http://api.test", supabaseUrl: "http://sb.test", supabasePublishableKey: "pk" } }));

const { describeNotification, notificationHref } = await import("../notification-text");

const base = { id: "1", read_at: null, created_at: "2026-12-07T10:00:00Z" };
const ended = (payload: Record<string, unknown>) => ({ ...base, type: "auction.ended", payload: { auction_id: "a1", title: "Brass lamp", ...payload } });

describe("closing notice when your own bid was invalid", () => {
  it("says the bid was not valid and not considered, whatever the outcome", () => {
    for (const outcome of ["sold", "reserve_not_met", "no_valid_bids"]) {
      const text = describeNotification(ended({ outcome, your_bid_valid: false }) as never);
      expect(text).toBe('"Brass lamp" has closed. Your bid was not valid at closing and was not considered. See the results');
    }
  });
  it("never mentions amounts, winners or other bidders", () => {
    const text = describeNotification(ended({ outcome: "sold", your_bid_valid: false }) as never).toLowerCase();
    expect(text).not.toMatch(/₹|inr|\bwon\b|\blost\b|winner|other bidder|tamper/);
  });
  it("keeps the existing wording for valid bids", () => {
    expect(describeNotification(ended({ outcome: "reserve_not_met", your_bid_valid: true }) as never))
      .toBe('"Brass lamp" closed without a sale (reserve not met)');
    expect(describeNotification(ended({ outcome: "sold", your_bid_valid: true }) as never))
      .toBe('"Brass lamp" has closed. See the results');
    // Older rows without the flag are treated as valid (no false alarm).
    expect(describeNotification(ended({ outcome: "sold" }) as never)).toBe('"Brass lamp" has closed. See the results');
  });
});

describe("notification links", () => {
  it("sends AI quota alerts to the Owner console's quota section", () => {
    expect(notificationHref({ ...base, type: "ai.quota_threshold", payload: { provider: "groq", threshold: 85, used: 85, limit: 100 } } as never))
      .toBe("/owner?section=quotas");
  });
  it("opens the auction for auction notifications", () => {
    for (const type of ["auction.won", "auction.ended", "auction.ended_withdrawn", "auction.cancelled", "auction.published"]) {
      expect(notificationHref({ ...base, type, payload: { auction_id: "abc-123", title: "T" } } as never)).toBe("/auctions/abc-123");
    }
  });
  it("encodes ids and returns null when there is nothing to open", () => {
    expect(notificationHref({ ...base, type: "auction.won", payload: { auction_id: "a/b?c" } } as never)).toBe("/auctions/a%2Fb%3Fc");
    expect(notificationHref({ ...base, type: "something.else", payload: {} } as never)).toBeNull();
    expect(notificationHref({ ...base, type: "auction.won", payload: { auction_id: 42 } } as never)).toBeNull();
  });
});
