"use client";

import { ArrowRight, Download, FileText, History, ImageOff } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import { useMe } from "@/features/auth/hooks/use-me";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { MY_BIDS_PAGE_SIZE, type MyBidSummary, useMyBids } from "../api";
import { downloadReceiptPdf } from "../receipt-pdf";
import { downloadReceipt, loadReceipt, type LocalReceipt } from "../receipt-store";
import { BidHistoryDialog } from "./bid-history-dialog";

type Tab = "all" | "active" | "closed" | "withdrawn";
const TABS: { value: Tab; label: string }[] = [
  { value: "all", label: "All bids" },
  { value: "active", label: "Active" },
  { value: "closed", label: "Closed" },
  { value: "withdrawn", label: "Withdrawn" },
];

/** Active = a live, not-withdrawn sealed bid. Closed = the auction ended (any state). */
export function bidTab(b: MyBidSummary): Exclude<Tab, "all"> {
  if (b.is_closed || b.status === "closed" || b.status === "cancelled" || b.status === "closing") return "closed";
  return b.withdrawn ? "withdrawn" : "active";
}

/**
 * Figma 06 "My Bids". The server never returns a live amount: an amount is shown only from this
 * device's local receipt for the CURRENT revision (matching commitment). Results appear only after
 * official closure, and contain only this bidder's own data.
 */
export function MyBids({ bidderId }: { bidderId: string }) {
  const [page, setPage] = useState(1);
  const [tab, setTab] = useState<Tab>("all");
  const { data, error, isPending, refetch } = useMyBids(page);

  if (isPending) {
    return (
      <div aria-busy="true">
        <div className="bg-carbon"><div className="page-container grid grid-cols-2 gap-6 py-8 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-14 bg-white/10" />)}
        </div></div>
        <div className="page-container grid gap-4 py-8">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-40 rounded-sm" />)}
        </div>
      </div>
    );
  }
  if (error) return <div className="page-container py-10"><ErrorState error={error} onRetry={() => refetch()} /></div>;

  const items = data.items;
  const counts = { all: items.length, active: 0, closed: 0, withdrawn: 0 };
  for (const b of items) counts[bidTab(b)] += 1;
  const stats = [
    { label: "Auctions participated in", value: data.total },
    { label: "Active sealed bids", value: counts.active },
    { label: "Revisions submitted", value: items.reduce((n, b) => n + b.revision, 0) },
    { label: "Withdrawn bids", value: items.filter((b) => b.withdrawn).length },
  ];
  const shown = tab === "all" ? items : items.filter((b) => bidTab(b) === tab);
  const pages = Math.max(1, Math.ceil(data.total / MY_BIDS_PAGE_SIZE));

  return (
    <>
      <section className="bg-carbon text-white" aria-label="Your bidding summary">
        <dl className="page-container grid grid-cols-2 gap-x-6 gap-y-6 py-8 lg:grid-cols-4">
          {stats.map((s) => (
            <div key={s.label} className="grid gap-1 border-l border-white/20 pl-4">
              <dt className="eyebrow text-[11px] text-white/70">{s.label}</dt>
              <dd className="font-heading text-4xl tabular-nums">{s.value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="page-container grid gap-6 py-8">
        <div role="tablist" aria-label="Filter bids" className="flex flex-wrap gap-1 border-b border-plinth">
          {TABS.map((t) => (
            <button key={t.value} type="button" role="tab" aria-selected={tab === t.value} onClick={() => setTab(t.value)}
                    className={cn("-mb-px border-b-2 px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-oxblood",
                      tab === t.value ? "border-oxblood text-oxblood" : "border-transparent text-muted-foreground hover:text-carbon")}>
              {t.label} <span className="tabular-nums text-muted-foreground">({counts[t.value]})</span>
            </button>
          ))}
        </div>

        {items.length === 0 ? (
          <div className="grid justify-items-center gap-4">
            <EmptyState title="You have not placed any bids yet" description="Sealed bids you place appear here with their receipts." />
            <Link href="/marketplace" className={buttonVariants({ className: "rounded-sm" })}>Browse auctions <ArrowRight aria-hidden /></Link>
          </div>
        ) : shown.length === 0 ? (
          <EmptyState title={`No ${TABS.find((t) => t.value === tab)?.label.toLowerCase()} right now`} />
        ) : (
          <ul className="grid gap-4">
            {shown.map((b) => <li key={b.bid_id}><ParticipationCard bid={b} bidderId={bidderId} /></li>)}
          </ul>
        )}

        <Pagination page={page} pages={pages} label="My Bids pages" onChange={setPage} />
      </div>
    </>
  );
}

/** Figma "Bidder / Participation card". */
function ParticipationCard({ bid, bidderId }: { bid: MyBidSummary; bidderId: string }) {
  const { data: me } = useMe();
  const [historyOpen, setHistoryOpen] = useState(false);
  const [local] = useState<LocalReceipt | null>(() => {
    if (typeof window === "undefined") return null;
    const r = loadReceipt(bid.auction_id, bidderId);
    return r && r.commitment === bid.commitment ? r : null; // only the CURRENT revision's receipt
  });
  const kind = bidTab(bid);
  const href = `/auctions/${bid.auction_id}`;
  const r = bid.result;
  const link = "inline-flex items-center gap-1 text-sm font-medium text-oxblood hover:underline";

  return (
    <article className="grid gap-4 rounded-sm border border-plinth bg-paper p-4 sm:grid-cols-[160px_minmax(0,1fr)] sm:p-5">
      <Link href={href} className="relative block aspect-[4/3] overflow-hidden rounded-sm bg-stone sm:aspect-square" tabIndex={-1} aria-hidden>
        {bid.primary_image_url ? (
          <Image src={bid.primary_image_url} alt="" fill sizes="160px" className="object-cover" />
        ) : (
          <span className="grid size-full place-items-center text-muted-foreground"><ImageOff className="size-6" /></span>
        )}
      </Link>

      <div className="grid min-w-0 gap-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="grid min-w-0 gap-1">
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <StatusBadge status={bid.status} />
              {bid.withdrawn && <span className="rounded-sm bg-oxblood/10 px-2 py-1 text-[11px] font-medium leading-none text-oxblood">Withdrawn</span>}
              <span>{bid.category}</span>
            </div>
            <h2 className="text-xl font-medium leading-snug break-words"><Link href={href} className="hover:underline">{bid.title}</Link></h2>
          </div>
          <p className="text-sm text-muted-foreground">Revision {bid.revision}</p>
        </div>

        <div className="grid gap-3 rounded-sm bg-stone p-4 sm:grid-cols-2">
          <div className="grid gap-1">
            <p className="eyebrow text-[11px] text-muted-foreground">
              {bid.withdrawn ? "Withdrawn offer" : "My latest sealed offer"}
            </p>
            {local ? (
              <p className={cn("font-heading text-3xl tabular-nums", bid.withdrawn && "text-muted-foreground line-through")}>
                {formatMoney(local.amount, bid.currency)}
              </p>
            ) : r?.my_amount != null ? (
              <p className="font-heading text-3xl tabular-nums">{formatMoney(r.my_amount, bid.currency)}</p>
            ) : (
              <p className="text-sm">
                <span className="font-medium">Not available on this device.</span>{" "}
                <span className="text-muted-foreground">{kind === "closed" ? "It was not revealed in your result." : "Amounts stay on the device you bid from."}</span>
              </p>
            )}
          </div>
          <dl className="grid content-start gap-1 text-sm">
            <div className="flex gap-1.5"><dt className="text-muted-foreground">First bid</dt><dd className="tabular-nums">{formatDateTime(bid.first_submitted_at)}</dd></div>
            {bid.revision > 1 && <div className="flex gap-1.5"><dt className="text-muted-foreground">Latest</dt><dd className="tabular-nums">{formatDateTime(bid.submitted_at)}</dd></div>}
            {bid.withdrawn_at && <div className="flex gap-1.5"><dt className="text-muted-foreground">Withdrawn</dt><dd className="tabular-nums">{formatDateTime(bid.withdrawn_at)}</dd></div>}
            <div className="flex gap-1.5"><dt className="text-muted-foreground">{kind === "closed" ? "Closed" : "Closes"}</dt><dd className="tabular-nums">{formatDateTime(bid.end_time)}</dd></div>
          </dl>
        </div>

        <Outcome bid={bid} />

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Link href={href} className={link}>View auction <ArrowRight className="size-3.5" aria-hidden /></Link>
          {kind === "active" && <Link href={`${href}#bid-receipt`} className={link}>Revise or withdraw</Link>}
          {kind === "withdrawn" && bid.revisions_remaining > 0 && <Link href={href} className={link}>Place a new bid</Link>}
          {local && (
            <>
              <button type="button" className={link}
                      onClick={() => downloadReceiptPdf(local, { auctionTitle: bid.title, currency: bid.currency, bidderName: me?.full_name || "Bidder", bidderEmail: me?.email ?? null })
                        .catch(() => toast.error("Could not generate the PDF receipt"))}>
                <FileText className="size-3.5" aria-hidden /> Download PDF
              </button>
              <button type="button" className={link} onClick={() => downloadReceipt(local, bid.title)}>
                <Download className="size-3.5" aria-hidden /> Verification JSON
              </button>
            </>
          )}
          <button type="button" className={link} onClick={() => setHistoryOpen(true)}>
            <History className="size-3.5" aria-hidden /> Revision history
          </button>
        </div>
        <p className="font-mono text-[11px] text-muted-foreground break-all" title="Commitment of your latest revision">{bid.commitment}</p>
      </div>

      <BidHistoryDialog auctionId={bid.auction_id} title={bid.title} open={historyOpen} onOpenChange={setHistoryOpen} />
    </article>
  );
}

const OUTCOME: Record<string, string> = {
  winner: "Sold to the highest sealed bid",
  reserve_not_met: "Reserve price not met: item not sold",
  no_valid_bids: "No valid bids",
  no_bids: "No bids were placed",
};

/** Results only after official closure; a bid withdrawn at close is described neutrally. */
function Outcome({ bid }: { bid: MyBidSummary }) {
  const r = bid.result;
  if (bid.status === "cancelled") return <p className="text-sm text-muted-foreground">This auction was cancelled. No bid was opened.</p>;
  if (!bid.is_closed && bid.status !== "closed") {
    return bid.status === "closing"
      ? <p className="text-sm text-muted-foreground">Bidding has closed. Results are being verified.</p>
      : null;
  }
  if (!r) return <p className="text-sm text-muted-foreground">Results are being verified and will appear here.</p>;
  if (bid.withdrawn) {
    return <p className="text-sm">Your bid was withdrawn before closing and was not considered. <span className="text-muted-foreground">{OUTCOME[r.outcome]}.</span></p>;
  }
  return (
    <div className={cn("grid gap-1 rounded-sm p-3 text-sm ring-1", r.won ? "bg-[#dce7df] ring-live/30" : "ring-plinth")}>
      <p className="font-medium">{r.won ? "You won this auction" : r.my_rank ? `Your bid ranked #${r.my_rank}` : r.my_bid_verified === false ? "Your bid could not be verified" : OUTCOME[r.outcome]}</p>
      <p className="text-muted-foreground">
        {OUTCOME[r.outcome]}
        {r.clearing_price !== null && <> · Clearing price {formatMoney(r.clearing_price, bid.currency)}</>}
      </p>
    </div>
  );
}
