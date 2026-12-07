/** Pure helpers for the Owner's Email Delivery section (unit-tested without a DOM). */

export interface DeliveryOverview {
  mode: "log" | "sandbox" | "live";
  range_days: number;
  by_status: Record<"queued" | "sending" | "sent" | "failed_retrying" | "dead" | "skipped" | "cancelled", number>;
  by_template: { template: string; total: number; sent: number; failing: number }[];
  problems: {
    id: string; template: string; category: string; status: "failed_retrying" | "dead"; attempts: number;
    last_error: string | null; next_attempt_at: string; created_at: string;
  }[];
}

export const MODE_TEXT: Record<DeliveryOverview["mode"], string> = {
  log: "Log mode: emails are recorded but never sent.",
  sandbox: "Sandbox mode: only allow-listed test addresses receive email.",
  live: "Live mode: emails are delivered to recipients.",
};

const TEMPLATE: Record<string, string> = {
  bid_submitted: "Bid submitted", bid_resubmitted: "Bid re-submitted", bid_revised: "Bid revised",
  bid_withdrawn: "Bid withdrawn", result_won: "Result: won", result_closed: "Result: not winning",
  result_reserve_not_met: "Result: reserve not met", result_not_considered: "Result: not considered",
  result_withdrawn: "Result: bid withdrawn", auction_cancelled: "Auction cancelled", closing_reminder: "Closing reminder",
  admin_live: "Admin: auction live", admin_closing: "Admin: bidding closed", admin_results: "Admin: results ready",
  owner_quota_limit: "Owner: AI limit reached", owner_quota_warning: "Owner: AI usage warning", owner_milestone: "Owner: milestone",
};
export const templateLabel = (t: string) => TEMPLATE[t] ?? t;

/** Error codes are short machine codes (never addresses or provider text); explain the common ones. */
export function errorText(code: string | null): string {
  if (!code) return "—";
  if (code === "network") return "Network error reaching the provider";
  if (code === "http_429") return "Provider rate limit (429)";
  if (code.startsWith("http_5")) return `Provider unavailable (${code.slice(5)})`;
  if (code.startsWith("http_")) return `Rejected by provider (${code.slice(5)})`;
  if (code === "internal_error") return "Internal error";
  if (code === "unknown_template") return "Unknown template";
  return code;
}
