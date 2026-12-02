"use client";

import { Gavel, ShieldAlert, Trophy } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { useAdminResults } from "@/features/bidding/api";
import type { AuctionAdminDetail } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

const OUTCOME = {
  winner: "Sold",
  reserve_not_met: "Reserve not met",
  no_valid_bids: "No valid bids",
  no_bids: "No bids",
} as const;

/** Revealed results with bidder identities. The API only answers after closure. */
export function AdminResults({ auction }: { auction: AuctionAdminDetail }) {
  const { data, isPending, error } = useAdminResults(auction.id, auction.status === "closed");
  if (auction.status !== "closed") return null;

  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10" aria-labelledby="admin-results-title">
      <h2 id="admin-results-title" className="flex items-center gap-2 font-heading text-2xl">
        <Gavel className="size-5 text-brass" aria-hidden /> Results
      </h2>
      {isPending ? (
        <Skeleton className="h-32" />
      ) : error ? (
        <p className="text-sm text-destructive">Could not load results.</p>
      ) : (
        <>
          <div className="grid gap-1">
            <p className="text-sm text-muted-foreground">{OUTCOME[data.outcome]}</p>
            {data.clearing_price !== null && (
              <p className="font-heading text-3xl">{formatMoney(data.clearing_price, data.currency)}</p>
            )}
            {data.winner_name !== null && (
              <p className="flex items-center gap-1.5 text-sm"><Trophy className="size-4 text-success" aria-hidden /> {data.winner_name || "Unnamed bidder"}</p>
            )}
            <p className="text-xs text-muted-foreground">
              {data.valid_bids}/{data.total_bids} valid · finalised {formatDateTime(data.finalized_at)}
            </p>
          </div>
          {data.bids.length > 0 && (
            <ol className="divide-y rounded-xl text-sm ring-1 ring-foreground/10">
              {data.bids.map((b) => (
                <li key={b.commitment} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0">
                    <span className={cn("block truncate", b.is_winner && "font-medium")}>{b.bidder_name || "Unnamed bidder"}</span>
                    <span className="text-xs text-muted-foreground">revision {b.revision}</span>
                  </span>
                  {b.verified ? (
                    <span className={cn("tabular-nums", b.is_winner && "font-semibold text-success")}>
                      {formatMoney(b.amount ?? 0, data.currency)}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs text-destructive">
                      <ShieldAlert className="size-3.5" aria-hidden /> {b.invalid_reason}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}
