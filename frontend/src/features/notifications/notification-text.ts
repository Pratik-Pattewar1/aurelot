import type { AppNotification } from "@/features/bidding/api";
import { formatMoney } from "@/lib/format";

/**
 * One sentence per notification, shared by the bell, the Notifications page and live toasts.
 * Wording only uses the recipient's OWN payload: never another bidder, never an unrevealed
 * amount (the only amount is the winner's own winning bid, sent to the winner alone).
 */
export function describeNotification(n: AppNotification): string {
  const title = String(n.payload.title ?? "an auction");
  switch (n.type) {
    case "auction.won":
      return `You won "${title}" for ${formatMoney(Number(n.payload.amount), String(n.payload.currency ?? "INR"))}`;
    case "auction.published":
      return `New auction: "${title}"`;
    case "auction.cancelled":
      return `"${title}" was cancelled. Your sealed bid was never opened`;
    case "auction.ended_withdrawn":
      // Neutral by design: the withdrawn bid was never opened, so no won/lost wording.
      return `"${title}" has closed. Your bid was withdrawn before closing and was not considered`;
    case "auction.ended":
      // Your own bid failed the closing checks (decryption, commitment or starting price):
      // it was not considered, whatever the auction's outcome.
      if (n.payload.your_bid_valid === false) {
        return `"${title}" has closed. Your bid was not valid at closing and was not considered. See the results`;
      }
      return n.payload.outcome === "reserve_not_met"
        ? `"${title}" closed without a sale (reserve not met)`
        : `"${title}" has closed. See the results`;
    case "ai.quota_threshold": {
      const provider = n.payload.provider === "groq" ? "GroqCloud" : "Gemini";
      return Number(n.payload.threshold) >= 100
        ? `${provider} has reached its daily request limit (${n.payload.used}/${n.payload.limit}); AI uses fallbacks until it resets`
        : `${provider} has used ${n.payload.threshold}% of its daily request limit (${n.payload.used}/${n.payload.limit})`;
    }
    default:
      return `Update on "${title}"`;
  }
}

/** Where a notification leads, or null when there is nothing to open. */
export function notificationHref(n: AppNotification): string | null {
  if (n.type === "ai.quota_threshold") return "/owner?section=quotas"; // Owner-only alert: API Quota Monitoring
  const auctionId = typeof n.payload.auction_id === "string" ? n.payload.auction_id : "";
  return auctionId ? `/auctions/${encodeURIComponent(auctionId)}` : null;
}
