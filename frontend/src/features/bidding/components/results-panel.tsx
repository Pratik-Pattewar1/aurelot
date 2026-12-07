"use client";

import { CheckCircle2, Gavel, Loader2, ShieldAlert, Trophy, XCircle } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/hooks/use-me";
import { ApiError } from "@/lib/api/client";
import type { AuctionPublicDetail } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useMyBid, useResults } from "../api";
import { verifyReveal } from "../crypto";

const OUTCOME_TEXT = {
  winner: "Sold to the highest sealed bid",
  reserve_not_met: "Reserve price not met: item not sold",
  no_valid_bids: "No valid bids",
  no_bids: "No bids were placed",
} as const;

export function ResultsPanel({ auction }: { auction: AuctionPublicDetail }) {
  const { data: me } = useMe();
  const closed = auction.status === "closed";
  const results = useResults(auction.id, true, !closed);
  // Your own receipt status: a bid still withdrawn at close was never opened or considered.
  const myBid = useMyBid(auction.id, me?.role === "bidder");
  const withdrawnAtClose = Boolean(myBid.data?.bid?.withdrawn);
  const [selfCheck, setSelfCheck] = useState<boolean | null>(null);

  if (results.isPending || (results.error instanceof ApiError && results.error.code === "results_not_available")) {
    return (
      <div className="grid gap-2 rounded-sm border border-plinth bg-stone p-5 text-sm" role="status">
        <p className="eyebrow text-oxblood">Closing</p>
        <p className="flex items-center gap-2 text-lg font-medium">
          <Loader2 className="size-4 animate-spin text-oxblood" aria-hidden /> Bidding closed
        </p>
        <p className="text-muted-foreground">Bids are being unsealed and verified. Results appear here automatically.</p>
      </div>
    );
  }
  if (results.error) return <p className="text-sm text-destructive">Could not load results.</p>;

  const r = results.data;
  const mine = r.my_result;
  const myRevealed = mine ? r.bids.find((b) => b.commitment === mine.commitment) : undefined;

  async function checkMine() {
    if (!me || !myRevealed?.nonce || myRevealed.amount === null) return setSelfCheck(false);
    setSelfCheck(await verifyReveal(auction.id, me.id, myRevealed.amount, myRevealed.nonce, myRevealed.commitment));
  }

  return (
    <section className="grid gap-4" aria-labelledby="results-title">
      <div className="grid gap-1.5 rounded-sm border border-plinth bg-stone p-5">
        <p className="eyebrow text-oxblood">Auction closed · result</p>
        <p id="results-title" className="flex items-center gap-2 text-lg font-medium">
          <Gavel className="size-4 text-oxblood" aria-hidden /> {OUTCOME_TEXT[r.outcome]}
        </p>
        {r.clearing_price !== null && (
          <p className="font-heading text-4xl">{formatMoney(r.clearing_price, r.currency)}</p>
        )}
        <p className="text-xs text-muted-foreground">
          {r.valid_bids} valid of {r.total_bids} sealed bid{r.total_bids === 1 ? "" : "s"}
        </p>
      </div>

      {!mine && withdrawnAtClose && (
        <div className="grid gap-1 rounded-sm border border-plinth p-4 text-sm">
          <p className="eyebrow text-oxblood">Withdrawn · history retained</p>
          <p>Your bid was withdrawn before closing and was not considered. Your receipts and history remain available.</p>
        </div>
      )}

      {mine && (
        <div className={cn("grid gap-2 rounded-sm p-4 text-sm ring-1",
          mine.won ? "bg-[#dce7df] ring-live/30" : "bg-paper ring-plinth")}>
          <p className="flex items-center gap-2 font-medium">
            {mine.won ? <Trophy className="size-4 text-success" aria-hidden /> : <XCircle className="size-4 text-muted-foreground" aria-hidden />}
            {mine.won ? "You won this auction" : mine.rank ? `Your bid ranked #${mine.rank}` : "Your bid was not valid"}
          </p>
          {mine.amount !== null && <p>Your final bid: <strong>{formatMoney(mine.amount, r.currency)}</strong></p>}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" onClick={checkMine}>Verify my bid was counted correctly</Button>
            {selfCheck === true && (
              <span className="inline-flex items-center gap-1 text-xs text-success">
                <CheckCircle2 className="size-3.5" aria-hidden /> Matches your receipt
              </span>
            )}
            {selfCheck === false && (
              <span className="inline-flex items-center gap-1 text-xs text-destructive">
                <ShieldAlert className="size-3.5" aria-hidden /> Does not match
              </span>
            )}
          </div>
        </div>
      )}

      {r.bids.length > 0 && (
        <details className="group rounded-sm ring-1 ring-plinth">
          <summary className="cursor-pointer list-none px-4 py-3 text-sm font-medium">
            All revealed bids (anonymous) <span className="text-muted-foreground">({r.bids.length})</span>
          </summary>
          <ol className="divide-y border-t text-sm">
            {r.bids.map((b, i) => (
              <li key={b.commitment} className="flex items-center justify-between gap-3 px-4 py-2">
                <span className="flex min-w-0 items-center gap-2">
                  <span className="w-5 text-xs text-muted-foreground tabular-nums">{b.verified ? i + 1 : "–"}</span>
                  <code className="truncate font-mono text-[11px] text-muted-foreground" title={b.commitment}>
                    {b.commitment.slice(0, 16)}…
                  </code>
                </span>
                <span className={cn("shrink-0 tabular-nums", b.is_winner && "font-semibold text-success",
                                    !b.verified && "text-destructive line-through")}>
                  {b.amount !== null ? formatMoney(b.amount, r.currency) : "invalid"}
                </span>
              </li>
            ))}
          </ol>
          {r.commitments_root && (
            <p className="border-t px-4 py-2 font-mono text-[10px] break-all text-muted-foreground" title="Fingerprint of all commitments, fixed before decryption">
              root {r.commitments_root}
            </p>
          )}
        </details>
      )}
    </section>
  );
}
