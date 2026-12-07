import type { AppNotification } from "@/features/bidding/api";
import { formatDateTime, formatMoney } from "@/lib/format";

/**
 * One sentence per notification, shared by the bell, the Notifications page and live toasts.
 * Wording only uses the recipient's OWN payload: never another bidder, never an unrevealed
 * amount (the only amount is the winner's own winning bid, sent to the winner alone).
 */
const RESULT_OUTCOME: Record<string, string> = {
  winner: "sold to the highest valid bid",
  reserve_not_met: "no sale (reserve not met)",
  no_valid_bids: "no sale (no valid bids)",
  no_bids: "no sale (no bids were placed)",
};

const MILESTONE_METRIC: Record<string, string> = {
  registered_accounts: "registered accounts",
  sealed_bids: "sealed bids placed",
  auctions_sold: "auctions sold",
};

const closesAt = (n: AppNotification) =>
  typeof n.payload.end_time === "string" ? `closes ${formatDateTime(n.payload.end_time)}` : "closes soon";

export function describeNotification(n: AppNotification): string {
  const title = String(n.payload.title ?? "an auction");
  const revision = Number(n.payload.revision);
  switch (n.type) {
    // --- The bidder's own bid actions (no amount is ever stored in a notification) ---
    case "bid.submitted":
      return n.payload.resubmitted
        ? `Your sealed bid on "${title}" was re-submitted (revision ${revision})`
        : `Your sealed bid on "${title}" was submitted`;
    case "bid.revised":
      return `Your sealed bid on "${title}" was revised (revision ${revision})`;
    case "bid.withdrawn":
      return `Your bid on "${title}" was withdrawn. You can submit a new bid while the auction is live`;
    case "auction.closing_soon":
      return n.payload.bid_active === false
        ? `"${title}" ${closesAt(n)}. Your bid is withdrawn; you can submit a new one before it closes`
        : `"${title}" ${closesAt(n)}. Your sealed bid is in; you can still revise or withdraw it before then`;
    // --- The auction's Admin ---
    case "admin.auction_live":
      return `Your auction "${title}" is now live and accepting sealed bids`;
    case "admin.auction_closing":
      return `"${title}" has closed for bidding. Sealed bids are being opened and verified`;
    case "admin.results_available": {
      const count = Number(n.payload.total_bids);
      const bids = `${count} ${count === 1 ? "bid" : "bids"} considered`;
      return `Results for "${title}" are ready: ${RESULT_OUTCOME[String(n.payload.outcome)] ?? "closed"} · ${bids}`;
    }
    // --- The Owner ---
    case "owner.milestone": {
      const metric = MILESTONE_METRIC[String(n.payload.metric)] ?? "platform activity";
      return `Platform milestone: ${Number(n.payload.threshold).toLocaleString("en-IN")} ${metric}`;
    }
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
  if (n.type === "owner.milestone") return "/owner";
  const auctionId = typeof n.payload.auction_id === "string" ? n.payload.auction_id : "";
  if (!auctionId) return null;
  // Admin notices open the auction's management page (results and lifecycle live there).
  if (n.type.startsWith("admin.")) return `/admin/auctions/${encodeURIComponent(auctionId)}`;
  return `/auctions/${encodeURIComponent(auctionId)}`;
}

/**
 * Notices about something the user just did themselves (their own bid actions). The page they
 * acted on already confirmed it, so these refresh the bell silently instead of popping a toast.
 */
export function isSelfInitiated(n: AppNotification): boolean {
  return n.type === "bid.submitted" || n.type === "bid.revised" || n.type === "bid.withdrawn";
}
