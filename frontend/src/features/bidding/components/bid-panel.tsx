"use client";

import { Copy, Download, FileText, Lock, ShieldCheck } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { ApiError } from "@/lib/api/client";
import type { AuctionPublicDetail } from "@/lib/api/types";
import { formatDateTime, formatMoney, rupeesToPaise } from "@/lib/format";
import { useNow } from "@/lib/use-now";

import { useMyBid, useSubmitBid } from "../api";
import { sealBid } from "../crypto";
import { downloadReceiptPdf } from "../receipt-pdf";
import { downloadReceipt, loadReceipt, saveReceipt, type LocalReceipt } from "../receipt-store";
import { BidCelebration, type CelebrationKind } from "./bid-celebration";
import { ResultsPanel } from "./results-panel";

const ERRORS: Record<string, string> = {
  bidding_closed: "Bidding for this auction has closed.",
  bidding_not_open: "Bidding has not opened yet.",
  bid_too_low: "Your bid must be at least the starting price.",
  commitment_reused: "That sealed bid was already used. Please submit again.",
  revision_limit: "You have reached the maximum number of revisions.",
  admins_cannot_bid: "Administrators cannot place bids.",
  bidding_unavailable: "Bidding is temporarily unavailable. Please try again shortly.",
};

export function BidPanel({ auction }: { auction: AuctionPublicDetail }) {
  const { data: me } = useMe();
  const now = useNow();
  const ended = now !== null && now >= Date.parse(auction.end_time);

  if (auction.status === "closed" || auction.status === "closing" || (auction.status === "live" && ended)) {
    return <ResultsPanel auction={auction} />;
  }
  if (!me) return <Skeleton className="h-40 rounded-xl" />;
  if (me.role !== "bidder") {
    return (
      <Notice title={me.role === "owner" ? "Owners cannot bid" : "Administrators cannot bid"}>
        Managing auctions and bidding on them would be a conflict of interest. Sign in with a bidder account to bid.
      </Notice>
    );
  }
  if (auction.status === "scheduled") {
    return (
      <Notice title="Bidding opens soon">
        You can place a sealed bid from {formatDateTime(auction.start_time)}.
      </Notice>
    );
  }
  if (auction.status !== "live") return null;
  return <LiveBidForm auction={auction} bidderId={me.id} />;
}

function Notice({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-2 rounded-xl border border-dashed p-4 text-sm">
      <p className="flex items-center gap-2 font-medium">
        <Lock className="size-4 text-brass" aria-hidden /> {title}
      </p>
      <p className="text-muted-foreground">{children}</p>
    </div>
  );
}

function LiveBidForm({ auction, bidderId }: { auction: AuctionPublicDetail; bidderId: string }) {
  const myBid = useMyBid(auction.id);
  const submit = useSubmitBid(auction.id);
  const { data: me } = useMe();
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const [celebration, setCelebration] = useState<CelebrationKind | null>(null);
  const celebrated = useRef<string | null>(null);
  const [local, setLocal] = useState<LocalReceipt | null>(() =>
    typeof window === "undefined" ? null : loadReceipt(auction.id, bidderId),
  );

  const server = myBid.data?.bid ?? null;
  // Only trust the local amount if it belongs to the server's CURRENT sealed bid.
  const knownAmount = local && server && local.commitment === server.commitment ? local.amount : null;

  function review(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const paise = rupeesToPaise(input);
    if (paise === null || Number.isNaN(paise)) return setError("Enter an amount like 2500 or 2500.50.");
    if (paise < auction.starting_price)
      return setError(`Your bid must be at least ${formatMoney(auction.starting_price, auction.currency)}.`);
    setConfirming(paise);
  }

  async function seal(paise: number) {
    try {
      const payload = await sealBid(auction.id, bidderId, paise); // nonce + commitment computed in this browser
      const receipt = await submit.mutateAsync(payload);
      if (receipt.commitment !== payload.commitment) throw new Error("Receipt mismatch");
      const stored: LocalReceipt = {
        auctionId: auction.id, bidderId, amount: paise, nonce: payload.nonce, commitment: receipt.commitment,
        revision: receipt.revision, submittedAt: receipt.submitted_at,
      };
      saveReceipt(stored);
      setLocal(stored);
      setInput("");
      // Celebrate ONLY a newly stored commitment confirmed by the backend: never a duplicate resend
      // (the API flags it), and never twice for the same commitment/revision (re-renders, retries).
      const key = `${receipt.commitment}:${receipt.revision}`;
      if (!receipt.duplicate && celebrated.current !== key) {
        celebrated.current = key;
        setCelebration(receipt.revision === 1 ? "submitted" : "revised");
      }
    } catch (e) {
      setError(e instanceof ApiError ? (ERRORS[e.code] ?? e.message) : "Could not submit your bid. Please try again.");
    } finally {
      setConfirming(null);
    }
  }

  return (
    <div className="grid min-w-0 gap-5">
      {myBid.isPending ? (
        <Skeleton className="h-40 rounded-xl" />
      ) : server ? (
        <section id="bid-receipt" tabIndex={-1} className="grid min-w-0 scroll-mt-24 gap-4 rounded-xl bg-success/8 p-4 ring-1 ring-success/25 focus-visible:outline-none" aria-label="Your sealed bid">
          <div className="flex items-center justify-between gap-2">
            <p className="flex items-center gap-2 text-sm font-medium">
              <ShieldCheck className="size-4 shrink-0 text-success" aria-hidden /> Your bid is sealed
            </p>
            <span className="shrink-0 rounded-full bg-background/80 px-2 py-0.5 text-[11px] font-medium text-muted-foreground ring-1 ring-foreground/10">
              Revision {server.revision}
            </span>
          </div>

          <div className="grid gap-0.5">
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Your current bid</p>
            <p className="font-heading text-3xl leading-tight tabular-nums">
              {knownAmount !== null ? formatMoney(knownAmount, auction.currency) : "Hidden"}
            </p>
            {knownAmount === null && (
              <p className="text-xs text-muted-foreground">
                The amount is only stored on the device you bid from. The server keeps it encrypted until closing.
              </p>
            )}
          </div>

          <div className="grid min-w-0 gap-2">
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Receipt (commitment)</p>
            {/* Wraps instead of forcing one 64-char line: a nowrap hash was what widened the card. */}
            <code className="block min-w-0 rounded-lg bg-background/80 px-3 py-2 font-mono text-[11px] leading-relaxed break-all ring-1 ring-foreground/5">
              {server.commitment}
            </code>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" className="h-8 flex-1"
                      onClick={() => navigator.clipboard?.writeText(server.commitment).then(() => toast.success("Receipt copied"))}>
                <Copy aria-hidden /> Copy
              </Button>
            </div>
            {local && local.commitment === server.commitment && (
              <div className="grid gap-1.5">
                <Button size="sm" className="h-8" onClick={() => {
                  downloadReceiptPdf(local, {
                    auctionTitle: auction.title, currency: auction.currency,
                    bidderName: me?.full_name || "Bidder", bidderEmail: me?.email ?? null,
                  }).catch(() => toast.error("Could not generate the PDF receipt"));
                }}>
                  <FileText aria-hidden /> Download PDF receipt
                </Button>
                <button type="button" className="text-xs text-muted-foreground underline-offset-4 hover:underline"
                        onClick={() => downloadReceipt(local, auction.title)}>
                  <Download className="mr-1 inline size-3" aria-hidden />Verification data (JSON)
                </button>
              </div>
            )}
          </div>
        </section>
      ) : null}

      <form onSubmit={review} className="grid min-w-0 gap-2" noValidate>
        <Label htmlFor="bid-amount" className="font-medium">
          {server ? "Revise your sealed bid" : "Place your sealed bid"}
        </Label>
        <div className="flex min-w-0 gap-2">
          <div className="relative min-w-0 flex-1">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground" aria-hidden>₹</span>
            <Input id="bid-amount" inputMode="decimal" autoComplete="off" placeholder={String(auction.starting_price / 100)}
                   value={input} onChange={(e) => { setInput(e.target.value); setError(null); }}
                   aria-invalid={Boolean(error) || undefined} aria-describedby="bid-help"
                   className="h-10 pl-7 tabular-nums" />
          </div>
          <Button type="submit" className="h-10 shrink-0 px-4" disabled={submit.isPending || !input.trim()}>
            <Lock aria-hidden /> {server ? "Revise" : "Seal bid"}
          </Button>
        </div>
        {error ? (
          <Alert variant="destructive" role="alert"><AlertDescription>{error}</AlertDescription></Alert>
        ) : (
          <p id="bid-help" className="text-xs text-muted-foreground">
            Minimum {formatMoney(auction.starting_price, auction.currency)}. You can revise until closing; only your latest bid counts.
          </p>
        )}
      </form>

      <BidCelebration
        kind={celebration}
        onClose={() => setCelebration(null)}
        onViewReceipt={() => {
          setCelebration(null);
          requestAnimationFrame(() => {
            const el = document.getElementById("bid-receipt");
            el?.scrollIntoView({ behavior: "smooth", block: "center" });
            el?.focus({ preventScroll: true });
          });
        }}
      />
      <AlertDialog open={confirming !== null} onOpenChange={(open) => !open && !submit.isPending && setConfirming(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Seal a bid of {confirming !== null ? formatMoney(confirming, auction.currency) : ""}?</AlertDialogTitle>
            <AlertDialogDescription>
              Your browser creates a secret random value and a cryptographic commitment. Nobody, including
              administrators, can see the amount until the auction closes.
              {server ? " This replaces your current sealed bid." : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={submit.isPending}>Go back</AlertDialogCancel>
            <Button disabled={submit.isPending} onClick={() => confirming !== null && seal(confirming)}>
              {submit.isPending ? "Sealing…" : "Seal & submit"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
