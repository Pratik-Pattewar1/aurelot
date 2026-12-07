"use client";

import { ArrowRight, Copy, Download, FileText, History, Lock } from "lucide-react";
import Link from "next/link";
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
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { ApiError } from "@/lib/api/client";
import type { AuctionPublicDetail } from "@/lib/api/types";
import { formatDateTime, formatMoney, rupeesToPaise } from "@/lib/format";
import { useNow } from "@/lib/use-now";
import { cn } from "@/lib/utils";

import { type BidReceipt, useMyBid, useSubmitBid, useWithdrawBid } from "../api";
import { sealBid } from "../crypto";
import { downloadReceiptPdf } from "../receipt-pdf";
import { downloadReceipt, loadReceipt, saveReceipt, type LocalReceipt } from "../receipt-store";
import { BidCelebration, type CelebrationKind } from "./bid-celebration";
import { BidHistoryDialog } from "./bid-history-dialog";
import { ResultsPanel } from "./results-panel";

export const MAX_REVISIONS = 50; // mirrors backend MAX_REVISIONS (withdraw + re-bid cycles count too)

const ERRORS: Record<string, string> = {
  bidding_closed: "Bidding for this auction has closed.",
  bidding_not_open: "Bidding has not opened yet.",
  bid_too_low: "Your bid must be at least the starting price.",
  commitment_reused: "That sealed bid was already used. Please submit again.",
  revision_limit: "You have reached the maximum number of revisions for this auction.",
  admins_cannot_bid: "Administrators and the Owner cannot place or withdraw bids.",
  bidding_unavailable: "Bidding is temporarily unavailable. Please try again shortly.",
  already_withdrawn: "Your bid on this auction is already withdrawn.",
  no_bid: "You have no bid on this auction.",
};
const message = (e: unknown, fallback: string) =>
  e instanceof ApiError ? (ERRORS[e.code] ?? e.message) : fallback;

/** Panel shell (Figma "Bidder / Private bid panel"): Stone surface, mono eyebrow, sans heading. */
export function PrivatePanel({ eyebrow, title, tone = "default", children }: {
  eyebrow: string; title: string; tone?: "default" | "live" | "oxblood"; children: React.ReactNode;
}) {
  return (
    <section className="grid min-w-0 gap-4 rounded-sm border border-plinth bg-stone p-5 sm:p-6" aria-label={title}>
      <div className="grid gap-2">
        <p className={cn("eyebrow", tone === "live" ? "text-live" : "text-oxblood")}>{eyebrow}</p>
        <h2 className="text-2xl font-medium leading-tight">{title}</h2>
      </div>
      {children}
    </section>
  );
}

export function BidPanel({ auction }: { auction: AuctionPublicDetail }) {
  const { data: me, isPending } = useMe();
  const now = useNow();
  const ended = now !== null && now >= Date.parse(auction.end_time);
  const here = `/auctions/${auction.id}`;

  if (isPending) return <Skeleton className="h-48 rounded-sm" />;

  if (auction.status === "closed" || auction.status === "closing" || (auction.status === "live" && ended)) {
    if (!me) {
      return (
        <PrivatePanel eyebrow="Results · sign-in required" title={auction.status === "closed" ? "This auction has closed" : "Bidding has closed"}>
          <p className="text-sm text-muted-foreground">Sign in to see the published result and, if you took part, your own outcome.</p>
          <SignInButtons next={here} label="Sign in to see results" />
        </PrivatePanel>
      );
    }
    return <ResultsPanel auction={auction} />;
  }

  if (!me) {
    return (
      <PrivatePanel eyebrow="Auction detail / Signed out" title={auction.status === "scheduled" ? "Bidding opens soon" : "Sign in to bid"}>
        <p className="text-sm text-muted-foreground">
          Sign in to a bidder account to place an offer. While bidding is live, individual offers stay sealed.
        </p>
        <SignInButtons next={here} label="Sign in to bid" />
      </PrivatePanel>
    );
  }
  if (me.role !== "bidder") {
    return (
      <PrivatePanel eyebrow="Bidding unavailable" title={me.role === "owner" ? "Owners cannot bid" : "Administrators cannot bid"}>
        <p className="text-sm text-muted-foreground">
          Managing auctions and bidding on them would be a conflict of interest. Use a bidder account to take part.
        </p>
      </PrivatePanel>
    );
  }
  if (auction.status === "scheduled") {
    return (
      <PrivatePanel eyebrow="Private to you" title="Bidding opens soon">
        <p className="text-sm text-muted-foreground">You can place a sealed bid from {formatDateTime(auction.start_time)}.</p>
      </PrivatePanel>
    );
  }
  if (auction.status !== "live") return null;
  return <LiveBidding auction={auction} bidderId={me.id} />;
}

function SignInButtons({ next, label }: { next: string; label: string }) {
  const n = encodeURIComponent(next);
  return (
    <div className="flex flex-wrap gap-2">
      <Link href={`/login?next=${n}`} className={buttonVariants({ className: "h-11 rounded-sm px-5" })}>
        {label} <ArrowRight aria-hidden />
      </Link>
      <Link href={`/register?next=${n}`} className={buttonVariants({ variant: "outline", className: "h-11 rounded-sm border-carbon/70 px-5" })}>
        Create account <ArrowRight aria-hidden />
      </Link>
    </div>
  );
}

function LiveBidding({ auction, bidderId }: { auction: AuctionPublicDetail; bidderId: string }) {
  const myBid = useMyBid(auction.id);
  const submit = useSubmitBid(auction.id);
  const withdraw = useWithdrawBid(auction.id);
  const { data: me } = useMe();
  const [confirming, setConfirming] = useState<number | null>(null);
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [celebration, setCelebration] = useState<CelebrationKind | null>(null);
  const celebrated = useRef<string | null>(null);
  const [local, setLocal] = useState<LocalReceipt | null>(() =>
    typeof window === "undefined" ? null : loadReceipt(auction.id, bidderId),
  );

  if (myBid.isPending) return <Skeleton className="h-56 rounded-sm" />;
  const server = myBid.data?.bid ?? null;
  // The local amount is trusted ONLY when it belongs to the server's current revision.
  const mineHere = local && server && local.commitment === server.commitment ? local : null;
  const remaining = server ? Math.max(MAX_REVISIONS - server.revision, 0) : MAX_REVISIONS;

  async function seal(paise: number) {
    const wasWithdrawn = Boolean(server?.withdrawn);
    try {
      const payload = await sealBid(auction.id, bidderId, paise); // fresh nonce + commitment computed in this browser
      const receipt = await submit.mutateAsync(payload);
      if (receipt.commitment !== payload.commitment) throw new Error("Receipt mismatch");
      const stored: LocalReceipt = {
        auctionId: auction.id, bidderId, amount: paise, nonce: payload.nonce, commitment: receipt.commitment,
        revision: receipt.revision, submittedAt: receipt.submitted_at,
      };
      saveReceipt(stored);
      setLocal(stored);
      // Celebrate only a newly stored commitment confirmed by the backend, never a duplicate resend.
      const key = `${receipt.commitment}:${receipt.revision}`;
      if (!receipt.duplicate && celebrated.current !== key) {
        celebrated.current = key;
        setCelebration(receipt.revision === 1 ? "submitted" : wasWithdrawn ? "resubmitted" : "revised");
      }
    } catch (e) {
      setError(message(e, "Could not submit your bid. Please try again."));
    } finally {
      setConfirming(null);
    }
  }

  async function doWithdraw() {
    try {
      await withdraw.mutateAsync();
      toast.success("Bid withdrawn. Your receipt and history remain available.");
    } catch (e) {
      toast.error(message(e, "Could not withdraw your bid. Please try again."));
    } finally {
      setConfirmWithdraw(false);
    }
  }

  const receiptTools = server && (
    <ReceiptTools server={server} local={mineHere} auction={auction} onHistory={() => setHistoryOpen(true)}
                  bidderName={me?.full_name || "Bidder"} bidderEmail={me?.email ?? null} />
  );

  let panel: React.ReactNode;
  if (!server) {
    panel = (
      <PrivatePanel eyebrow="Private to you" title="Place your sealed bid">
        <AmountForm auction={auction} cta="Seal bid" pending={submit.isPending} error={error}
                    onError={setError} onReview={setConfirming} />
      </PrivatePanel>
    );
  } else if (server.withdrawn) {
    panel = (
      <PrivatePanel eyebrow="Withdrawn · history retained" title="Your bid was withdrawn">
        <AmountLine local={mineHere} server={server} currency={auction.currency} />
        <dl className="grid gap-1 text-sm">
          <Row label="Original">{formatDateTime(server.first_submitted_at)}</Row>
          {server.revision > 1 && <Row label="Last revised">{formatDateTime(server.submitted_at)}</Row>}
          {server.withdrawn_at && <Row label="Withdrawn">{formatDateTime(server.withdrawn_at)}</Row>}
        </dl>
        <p className="text-sm text-muted-foreground">
          This amount is no longer active and will not be considered. Your earlier receipt and history remain available.
        </p>
        {receiptTools}
        <div className="grid gap-3 border-t border-plinth pt-4">
          {remaining > 0 ? (
            <>
              <p className="font-medium">Place a new sealed bid</p>
              <AmountForm auction={auction} cta="Seal new bid" pending={submit.isPending} error={error}
                          onError={setError} onReview={setConfirming}
                          help={`A new bid uses a fresh secret and counts as revision ${server.revision + 1} (${remaining} remaining).`} />
            </>
          ) : (
            <p className="text-sm text-muted-foreground">New submissions are not available: the revision limit for this auction has been reached.</p>
          )}
        </div>
      </PrivatePanel>
    );
  } else {
    panel = (
      <PrivatePanel eyebrow={`Sealed · revision ${server.revision}`} title="Your bid is sealed" tone="live">
        <AmountLine local={mineHere} server={server} currency={auction.currency} />
        <dl className="grid gap-1 text-sm">
          <Row label="Original">{formatDateTime(server.first_submitted_at)}</Row>
          {server.revision > 1 && <Row label="Revised">{formatDateTime(server.submitted_at)}</Row>}
        </dl>
        {receiptTools}
        <div className="grid gap-3 border-t border-plinth pt-4">
          <p className="font-medium">Revise your sealed bid</p>
          {remaining > 0 ? (
            <AmountForm auction={auction} cta="Revise" pending={submit.isPending} error={error}
                        onError={setError} onReview={setConfirming}
                        help="Only your latest sealed bid counts. Each revision uses a fresh secret." />
          ) : (
            <p className="text-sm text-muted-foreground">You have reached the revision limit for this auction.</p>
          )}
          <button type="button" onClick={() => setConfirmWithdraw(true)} disabled={withdraw.isPending}
                  className="w-fit text-sm font-medium text-oxblood underline-offset-4 hover:underline disabled:opacity-60">
            Withdraw bid
          </button>
        </div>
      </PrivatePanel>
    );
  }

  return (
    <div className="grid min-w-0 gap-4">
      {panel}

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
            <AlertDialogTitle>
              {!server ? "Confirm your sealed bid" : server.withdrawn ? "Confirm your new sealed bid" : `Confirm revision ${server.revision + 1}`}
            </AlertDialogTitle>
            <AlertDialogDescription>
              You are sealing {confirming !== null ? formatMoney(confirming, auction.currency) : ""}. Your browser creates a
              secret random value and a cryptographic commitment; nobody, including administrators, can see the amount
              until the auction closes.
              {server && !server.withdrawn ? " This replaces your current sealed bid." : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={submit.isPending}>Go back</AlertDialogCancel>
            <Button disabled={submit.isPending} onClick={() => confirming !== null && seal(confirming)}>
              {submit.isPending ? "Sealing…" : "Seal and submit"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={confirmWithdraw} onOpenChange={(open) => !open && !withdraw.isPending && setConfirmWithdraw(false)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Withdraw revision {server?.revision}?</AlertDialogTitle>
            <AlertDialogDescription>
              Your current sealed bid will no longer count and will never be opened. Its receipt and your bid history stay
              on record. Before the deadline you can place a new sealed bid, which counts as a new revision.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={withdraw.isPending}>Keep my bid</AlertDialogCancel>
            <Button disabled={withdraw.isPending} onClick={doWithdraw}>
              {withdraw.isPending ? "Withdrawing…" : "Withdraw bid"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {server && <BidHistoryDialog auctionId={auction.id} open={historyOpen} onOpenChange={setHistoryOpen} />}
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap gap-x-1.5"><dt>{label}:</dt><dd className="tabular-nums">{children}</dd></div>
  );
}

/** The amount, only from this device's local receipt for the CURRENT revision. Never from the server. */
function AmountLine({ local, server, currency }: { local: LocalReceipt | null; server: BidReceipt; currency: string }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-2">
      {local ? (
        <p className={cn("font-heading text-4xl leading-none tabular-nums", server.withdrawn && "text-muted-foreground")}>
          {formatMoney(local.amount, currency)}
        </p>
      ) : (
        <div className="grid gap-1">
          <p className="text-lg font-medium">Amount unavailable on this device</p>
          <p className="text-xs text-muted-foreground">
            Your amount is kept only on the device you bid from; the server holds it encrypted until closing.
          </p>
        </div>
      )}
      <span className="text-sm">Revision {server.revision}</span>
    </div>
  );
}

function ReceiptTools({ server, local, auction, onHistory, bidderName, bidderEmail }: {
  server: BidReceipt; local: LocalReceipt | null; auction: AuctionPublicDetail; onHistory: () => void;
  bidderName: string; bidderEmail: string | null;
}) {
  return (
    <div id="bid-receipt" tabIndex={-1} className="grid min-w-0 scroll-mt-28 gap-2 focus-visible:outline-none">
      <p className="eyebrow text-muted-foreground">Receipt (commitment)</p>
      <code className="block min-w-0 rounded-sm bg-paper px-3 py-2 font-mono text-[11px] leading-relaxed break-all">
        {server.commitment}
      </code>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm font-medium text-oxblood">
        <button type="button" className="inline-flex items-center gap-1 hover:underline"
                onClick={() => navigator.clipboard?.writeText(server.commitment).then(() => toast.success("Receipt copied"))}>
          <Copy className="size-3.5" aria-hidden /> Copy
        </button>
        {local && (
          <>
            <button type="button" className="inline-flex items-center gap-1 hover:underline"
                    onClick={() => downloadReceiptPdf(local, { auctionTitle: auction.title, currency: auction.currency, bidderName, bidderEmail })
                      .catch(() => toast.error("Could not generate the PDF receipt"))}>
              <FileText className="size-3.5" aria-hidden /> Download PDF
            </button>
            <button type="button" className="inline-flex items-center gap-1 hover:underline" onClick={() => downloadReceipt(local, auction.title)}>
              <Download className="size-3.5" aria-hidden /> Verification JSON
            </button>
          </>
        )}
        <button type="button" className="inline-flex items-center gap-1 hover:underline" onClick={onHistory}>
          <History className="size-3.5" aria-hidden /> Revision history
        </button>
      </div>
    </div>
  );
}

function AmountForm({ auction, cta, pending, error, onError, onReview, help }: {
  auction: AuctionPublicDetail; cta: string; pending: boolean; error: string | null;
  onError: (e: string | null) => void; onReview: (paise: number) => void; help?: string;
}) {
  const [input, setInput] = useState("");
  const id = `bid-amount-${cta.replace(/\s+/g, "-").toLowerCase()}`;
  function review(event: React.FormEvent) {
    event.preventDefault();
    onError(null);
    const paise = rupeesToPaise(input);
    if (paise === null || Number.isNaN(paise)) return onError("Enter an amount like 2500 or 2500.50.");
    if (paise < auction.starting_price)
      return onError(`Your bid must be at least ${formatMoney(auction.starting_price, auction.currency)}.`);
    onReview(paise);
    setInput("");
  }
  return (
    <form onSubmit={review} className="grid min-w-0 gap-2" noValidate>
      <label htmlFor={id} className="sr-only">Bid amount in rupees</label>
      <div className="flex min-w-0 gap-2">
        <div className="relative min-w-0 flex-1">
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[15px]" aria-hidden>₹</span>
          <input id={id} inputMode="decimal" autoComplete="off" placeholder={String(auction.starting_price / 100)}
                 value={input} onChange={(e) => { setInput(e.target.value); onError(null); }}
                 aria-invalid={Boolean(error) || undefined} aria-describedby={`${id}-help`}
                 className="h-12 w-full rounded-sm border border-plinth bg-paper pl-7 pr-3 text-[15px] tabular-nums outline-none focus-visible:outline-2 focus-visible:outline-oxblood aria-invalid:border-destructive" />
        </div>
        <Button type="submit" className="h-12 shrink-0 rounded-sm px-5" disabled={pending || !input.trim()}>
          <Lock aria-hidden /> {cta}
        </Button>
      </div>
      <p id={`${id}-help`} role={error ? "alert" : undefined} className={cn("text-sm", error ? "text-destructive" : "text-muted-foreground")}>
        {error ?? help ?? `Minimum ${formatMoney(auction.starting_price, auction.currency)}. Your amount stays sealed until the auction closes.`}
      </p>
    </form>
  );
}
