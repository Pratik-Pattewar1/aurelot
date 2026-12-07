"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { BidPanel } from "@/features/bidding/components/bid-panel";
import { ApiError } from "@/lib/api/client";
import type { AuctionPublicDetail } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";

import { useAuction } from "../hooks/use-auctions";
import { Countdown } from "./countdown";
import { Gallery } from "./gallery";
import { StatusBadge } from "./status-badge";

/*
 * Figma 05 "Signed-out auction detail" and 06 "Auction detail". The page is PUBLIC: the API
 * returns public listing fields only (never the reserve price, bidder identities or amounts).
 * Bidding, results and receipts live in <BidPanel>, which requires sign-in.
 *
 * Every grid track is minmax(0, …) and every column min-w-0, so long unbreakable content
 * (a 64-character commitment) wraps instead of widening the sidebar.
 */
const PAGE_GRID = "grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(340px,440px)] lg:gap-8";

export function AuctionDetail({ id }: { id: string }) {
  const { data: auction, error, isPending, refetch } = useAuction(id);

  const back = (
    <Link href="/marketplace" className="inline-flex w-fit items-center gap-1.5 text-[15px] font-medium text-oxblood hover:underline">
      <ArrowLeft className="size-4" aria-hidden /> Marketplace
    </Link>
  );

  if (isPending) {
    return (
      <div aria-busy="true">
        <div className="border-b border-plinth/70 bg-stone">
          <div className="page-container grid gap-4 py-8">{back}<Skeleton className="h-12 w-2/3 bg-plinth" /></div>
        </div>
        <div className="page-container py-8">
          <div className={PAGE_GRID}>
            <Skeleton className="aspect-[16/9] rounded-sm" />
            <Skeleton className="h-96 rounded-sm" />
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page-container grid gap-6 py-10">
        {back}
        {error instanceof ApiError && error.status === 404 ? (
          <ErrorState error={new ApiError(404, "not_found", "This auction does not exist or is not published.")} />
        ) : (
          <ErrorState error={error} onRetry={() => refetch()} />
        )}
      </div>
    );
  }

  return (
    <article>
      <header className="border-b border-plinth/70 bg-stone">
        <div className="page-container grid gap-4 py-8 sm:py-10">
          {back}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[15px] text-muted-foreground">
            <StatusBadge status={auction.status} />
            <Link href={`/marketplace?category=${encodeURIComponent(auction.category)}`} className="hover:text-carbon hover:underline">
              {auction.category}
            </Link>
            {auction.item_condition && (<><span aria-hidden>/</span><span>{auction.item_condition}</span></>)}
          </div>
          <h1 className="font-heading text-4xl leading-[1.05] tracking-tight break-words sm:text-5xl lg:text-6xl">{auction.title}</h1>
        </div>
      </header>

      <div className="page-container py-8">
        <div className={PAGE_GRID}>
          <div className="grid min-w-0 content-start gap-6">
            <Gallery images={auction.images} title={auction.title} category={auction.category} />
            <About auction={auction} className="hidden lg:grid" />
          </div>

          <aside className="grid min-w-0 content-start gap-4 lg:sticky lg:top-28" aria-label="Auction facts and bidding">
            <Facts auction={auction} />
            <BidPanel auction={auction} />
          </aside>

          {/* Small screens: the description follows the bidding panel. */}
          <About auction={auction} className="lg:hidden" />
        </div>
      </div>
    </article>
  );
}

/** Figma "Bidder / Public auction facts". */
function Facts({ auction }: { auction: AuctionPublicDetail }) {
  return (
    <section className="grid gap-4 rounded-sm border border-plinth bg-paper p-5 sm:p-6" aria-label="Auction facts">
      <div className="flex items-start justify-between gap-3 border-b border-plinth pb-4">
        <div className="grid gap-1">
          <p className="eyebrow text-muted-foreground">Starting price</p>
          <p className="font-heading text-4xl leading-none tabular-nums sm:text-5xl">{formatMoney(auction.starting_price, auction.currency)}</p>
        </div>
        <StatusBadge status={auction.status} className="mt-1 shrink-0" />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-4 text-[15px]">
        <Fact label="Time remaining">
          <Countdown status={auction.status} startTime={auction.start_time} endTime={auction.end_time} />
        </Fact>
        <Fact label="Public sealed bids">{auction.bid_count ?? "Unavailable"}</Fact>
        <Fact label="Opens">{formatDateTime(auction.start_time)}</Fact>
        <Fact label="Closes">{formatDateTime(auction.end_time)}</Fact>
      </dl>
      <p className="text-sm text-muted-foreground">Times are shown in your local time zone. The deadline is enforced by the server.</p>
    </section>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 gap-1">
      <dt className="eyebrow text-[11px] text-muted-foreground">{label}</dt>
      <dd className="tabular-nums">{children}</dd>
    </div>
  );
}

function About({ auction, className }: { auction: AuctionPublicDetail; className?: string }) {
  return (
    <section className={`grid min-w-0 grid-cols-1 gap-3 rounded-sm border border-plinth bg-paper p-5 sm:p-6 ${className ?? ""}`} aria-label="About this item">
      <h2 className="text-2xl font-medium">About this item</h2>
      <p className="whitespace-pre-line wrap-anywhere text-[17px] leading-relaxed">
        {auction.description || "No description provided."}
      </p>
      <dl className="mt-1 flex flex-wrap gap-x-3 gap-y-1 border-t border-plinth pt-3 text-[15px]">
        {auction.item_condition && (
          <><div className="flex gap-1.5"><dt>Condition</dt><dd>{auction.item_condition}</dd></div><span aria-hidden>/</span></>
        )}
        <div className="flex gap-1.5"><dt>Category</dt><dd>{auction.category}</dd></div>
      </dl>
    </section>
  );
}
