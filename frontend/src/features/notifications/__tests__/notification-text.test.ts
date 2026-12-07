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

const { isSelfInitiated } = await import("../notification-text");
const note = (type: string, payload: Record<string, unknown>) => ({ ...base, type, payload: { auction_id: "a1", title: "Brass lamp", ...payload } }) as never;

describe("Step 2 notification wording", () => {
  it("describes the bidder's own bid actions without any amount", () => {
    expect(describeNotification(note("bid.submitted", { revision: 1, resubmitted: false }))).toBe('Your sealed bid on "Brass lamp" was submitted');
    expect(describeNotification(note("bid.submitted", { revision: 3, resubmitted: true }))).toBe('Your sealed bid on "Brass lamp" was re-submitted (revision 3)');
    expect(describeNotification(note("bid.revised", { revision: 2 }))).toBe('Your sealed bid on "Brass lamp" was revised (revision 2)');
    expect(describeNotification(note("bid.withdrawn", { revision: 2 }))).toMatch(/^Your bid on "Brass lamp" was withdrawn\./);
  });
  it("words the closing reminder by the recipient's own bid state", () => {
    expect(describeNotification(note("auction.closing_soon", { bid_active: true, end_time: "2026-12-08T10:00:00Z" })))
      .toMatch(/^"Brass lamp" closes .+\. Your sealed bid is in; you can still revise or withdraw it before then$/);
    expect(describeNotification(note("auction.closing_soon", { bid_active: false })))
      .toBe('"Brass lamp" closes soon. Your bid is withdrawn; you can submit a new one before it closes');
  });
  it("describes Admin auction events with the public outcome and bid count only", () => {
    expect(describeNotification(note("admin.auction_live", {}))).toBe('Your auction "Brass lamp" is now live and accepting sealed bids');
    expect(describeNotification(note("admin.auction_closing", {}))).toMatch(/has closed for bidding/);
    expect(describeNotification(note("admin.results_available", { outcome: "winner", total_bids: 2 })))
      .toBe('Results for "Brass lamp" are ready: sold to the highest valid bid · 2 bids considered');
    expect(describeNotification(note("admin.results_available", { outcome: "no_bids", total_bids: 1 }))).toMatch(/no bids were placed\) · 1 bid considered$/);
  });
  it("describes Owner milestones", () => {
    expect(describeNotification({ ...base, type: "owner.milestone", payload: { metric: "registered_accounts", threshold: 1000 } } as never))
      .toBe("Platform milestone: 1,000 registered accounts");
  });
  it("routes Admin notices to auction management and milestones to the Owner console", () => {
    expect(notificationHref(note("admin.results_available", {}))).toBe("/admin/auctions/a1");
    expect(notificationHref(note("auction.closing_soon", {}))).toBe("/auctions/a1");
    expect(notificationHref(note("bid.withdrawn", {}))).toBe("/auctions/a1");
    expect(notificationHref({ ...base, type: "owner.milestone", payload: { metric: "sealed_bids", threshold: 10 } } as never)).toBe("/owner");
  });
  it("does not pop a toast for the user's own bid actions", () => {
    for (const t of ["bid.submitted", "bid.revised", "bid.withdrawn"]) expect(isSelfInitiated(note(t, {}))).toBe(true);
    for (const t of ["auction.closing_soon", "admin.auction_live", "owner.milestone", "auction.won"]) expect(isSelfInitiated(note(t, {}))).toBe(false);
  });
});
