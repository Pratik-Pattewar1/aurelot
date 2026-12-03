"use client";

import { CircleSlash, Hourglass, Lock, ShieldAlert, ShieldCheck, Trophy, Users } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { useAdminResults } from "@/features/bidding/api";
import type { AuctionAdminDetail } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

const OUTCOME = {
  winner: "Sold to the highest valid bid",
  reserve_not_met: "Ended without a winner: reserve price not reached",
  no_valid_bids: "Ended without a winner: no valid bids",
  no_bids: "Ended without a winner: no bids were placed",
} as const;

const INVALID: Record<string, string> = {
  commitment_mismatch: "Commitment mismatch",
  decryption_failed: "Could not be decrypted",
  below_starting_price: "Below starting price",
};

/**
 * "Bid Results & Participants". Before closure only the sealed COUNT is shown (the
 * server never decrypts a live bid and the results API refuses until verified
 * closure), so no amounts, identities or leader can leak to administrators.
 */
export function AdminResults({ auction }: { auction: AuctionAdminDetail }) {
  const closed = auction.status === "closed";
  const { data, isPending, error } = useAdminResults(auction.id, closed);

  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10" aria-labelledby="admin-results-title">
      <h2 id="admin-results-title" className="flex items-center gap-2 font-heading text-2xl">
        <Users className="size-5 text-brass" aria-hidden /> Bid Results &amp; Participants
      </h2>

      {!closed ? (
        <Sealed auction={auction} />
      ) : isPending ? (
        <Skeleton className="h-40" />
      ) : error || !data ? (
        <p className="text-sm text-destructive" role="alert">Could not load the verified results.</p>
      ) : (
        <>
          <div className="grid gap-1">
            <p className="text-sm text-muted-foreground">{OUTCOME[data.outcome]}</p>
            {data.winner_id && (
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm">
                <Trophy className="size-4 text-success" aria-hidden />
                <span className="font-medium">{data.winner_name || "Unnamed bidder"}</span>
                {data.winner_email && <span className="text-muted-foreground">{data.winner_email}</span>}
              </p>
            )}
            <p className="text-xs text-muted-foreground">
              Finalised {formatDateTime(data.finalized_at)}
              {data.summary.closed_early_by_admin && " · closed early by an administrator"}
            </p>
          </div>

          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Stat label="Winning bid" value={money(data.summary.winning_bid, data.currency)} strong />
            <Stat label="Highest valid bid" value={money(data.summary.highest_valid_bid, data.currency)} />
            <Stat label="Second-highest" value={money(data.summary.second_highest_valid_bid, data.currency)} />
            <Stat label="Unique bidders" value={String(data.summary.unique_bidders)} />
            <Stat label="Valid bids" value={`${data.summary.valid_bids} of ${data.total_bids}`} />
            <Stat label="Revisions" value={String(data.summary.total_revisions)} />
            <Stat
              label="Reserve price"
              value={data.summary.reserve_price === null ? "None set"
                : `${money(data.summary.reserve_price, data.currency)} · ${data.summary.reserve_met ? "met" : "not met"}`}
              className="col-span-2 sm:col-span-3"
            />
          </dl>

          {data.bids.length > 0 && (
            <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
              <table className="w-full min-w-[560px] text-sm">
                <caption className="sr-only">Participants and their final sealed bids</caption>
                <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Bidder</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Final bid</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Revisions</th>
                    <th scope="col" className="px-3 py-2 font-medium">Final submission</th>
                    <th scope="col" className="px-3 py-2 font-medium">Commitment</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.bids.map((b) => (
                    <tr key={b.commitment} className={cn(b.is_winner && "bg-success/5")}>
                      <td className="max-w-[200px] px-3 py-2">
                        <span className={cn("flex items-center gap-1.5 truncate", b.is_winner && "font-medium")}>
                          {b.is_winner && <Trophy className="size-3.5 shrink-0 text-success" aria-label="Winner" />}
                          {b.bidder_name || "Unnamed bidder"}
                        </span>
                        <span className="block truncate text-xs text-muted-foreground">{b.bidder_email ?? b.bidder_id}</span>
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {b.verified ? money(b.amount, data.currency) : <span className="text-muted-foreground">Not counted</span>}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">{b.revision - 1}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{formatDateTime(b.submitted_at)}</td>
                      <td className="px-3 py-2">
                        {b.verified ? (
                          <span className="inline-flex items-center gap-1 text-xs text-success">
                            <ShieldCheck className="size-3.5" aria-hidden /> Verified
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-destructive">
                            <ShieldAlert className="size-3.5" aria-hidden /> {INVALID[b.invalid_reason ?? ""] ?? b.invalid_reason ?? "Invalid"}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function Sealed({ auction }: { auction: AuctionAdminDetail }) {
  const s = auction.status;
  const Icon = s === "cancelled" ? CircleSlash : s === "closing" ? Hourglass : Lock;
  const text =
    s === "cancelled" ? "This auction was cancelled. No winner is declared and sealed bids are never revealed."
    : s === "closing" ? "Bidding has stopped. The sealed-bid engine is verifying and revealing bids; results appear here shortly."
    : s === "draft" ? "Bids can be placed once the auction is published and live."
    : "Bids stay sealed until the auction closes. Amounts, bidder identities and the current leader are not visible to anyone, including administrators.";
  return (
    <div className="grid gap-3">
      <div className="flex items-baseline gap-2">
        <span className="font-heading text-4xl tabular-nums">{auction.bid_count}</span>
        <span className="text-sm text-muted-foreground">sealed bid{auction.bid_count === 1 ? "" : "s"}</span>
      </div>
      <p className="flex gap-2 text-sm text-muted-foreground">
        <Icon className="mt-0.5 size-4 shrink-0 text-brass" aria-hidden /> {text}
      </p>
    </div>
  );
}

function Stat({ label, value, strong, className }: { label: string; value: string; strong?: boolean; className?: string }) {
  return (
    <div className={cn("grid gap-0.5 rounded-xl bg-muted/40 p-3", className)}>
      <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</dt>
      <dd className={cn("tabular-nums", strong ? "font-heading text-xl" : "text-sm font-medium")}>{value}</dd>
    </div>
  );
}

const money = (v: number | null, currency: string) => (v === null ? "—" : formatMoney(v, currency));
