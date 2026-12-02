"use client";

import { ArrowLeft, CalendarClock, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { BidPanel } from "@/features/bidding/components/bid-panel";
import { ApiError } from "@/lib/api/client";
import { formatDateTime, formatMoney } from "@/lib/format";

import { useAuction } from "../hooks/use-auctions";
import { Countdown } from "./countdown";
import { Gallery } from "./gallery";
import { StatusBadge } from "./status-badge";

/*
 * Layout note (root cause of the earlier overflow): grid/flex items default to
 * `min-width: auto`, so one wide unbreakable child (the 64-char commitment hash)
 * stretched the sidebar's implicit grid column beyond its 380px track and pushed
 * right-aligned rows outside the card. Every track below is `minmax(0, ...)` and
 * every column is `min-w-0`, so content wraps instead of widening its parent.
 */
const PAGE_GRID =
  "grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(360px,400px)] lg:grid-rows-[auto_1fr] xl:grid-cols-[minmax(0,1fr)_420px] xl:gap-x-12";

export function AuctionDetail({ id }: { id: string }) {
  const { data: auction, error, isPending, refetch } = useAuction(id);

  const back = (
    <Link
      href="/marketplace"
      className="inline-flex w-fit items-center gap-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
    >
      <ArrowLeft className="size-4" aria-hidden /> Marketplace
    </Link>
  );

  if (isPending) {
    return (
      <div className="grid gap-6" aria-busy="true">
        {back}
        <div className={PAGE_GRID}>
          <div className="grid min-w-0 content-start gap-4">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-12 w-3/4" />
            <Skeleton className="aspect-[4/3] rounded-2xl" />
          </div>
          <Skeleton className="h-[480px] rounded-2xl" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="grid gap-6">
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
    <article className="grid gap-6">
      {back}

      <div className={PAGE_GRID}>
        {/* Left (row 1): title + gallery. On mobile the bidding card follows directly. */}
        <div className="grid min-w-0 content-start gap-6 lg:col-start-1 lg:row-start-1">
          <header className="grid gap-3">
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <StatusBadge status={auction.status} />
              <span className="rounded-full bg-muted px-2.5 py-0.5 text-xs font-medium text-foreground/80">{auction.category}</span>
              {auction.item_condition && (
                <span className="rounded-full px-2.5 py-0.5 text-xs ring-1 ring-inset ring-border">{auction.item_condition}</span>
              )}
            </div>
            <h1 className="font-heading text-4xl leading-[1.05] tracking-tight break-words sm:text-5xl">{auction.title}</h1>
          </header>

          <Gallery images={auction.images} title={auction.title} category={auction.category} />
        </div>

        {/* Left (row 2): description. Placed AFTER the card in source order for mobile. */}
        <section
          className="order-last grid min-w-0 gap-3 rounded-2xl bg-card p-6 ring-1 ring-foreground/10 lg:order-none lg:col-start-1 lg:row-start-2"
          aria-labelledby="about-title"
        >
            <h2 id="about-title" className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
              About this item
            </h2>
            <p className="whitespace-pre-line break-words leading-relaxed text-foreground/90">
              {auction.description || "No description provided."}
            </p>
            {auction.item_condition && (
              <dl className="mt-1 flex flex-wrap gap-x-6 gap-y-1 border-t pt-3 text-sm">
                <div className="flex gap-2"><dt className="text-muted-foreground">Condition</dt><dd className="font-medium">{auction.item_condition}</dd></div>
                <div className="flex gap-2"><dt className="text-muted-foreground">Category</dt><dd className="font-medium">{auction.category}</dd></div>
              </dl>
            )}
        </section>

        {/* Right: one bidding card holding ALL auction facts and bid controls */}
        <aside className="min-w-0 self-start lg:sticky lg:top-24 lg:col-start-2 lg:row-span-2 lg:row-start-1" aria-label="Bidding">
          <div className="overflow-hidden rounded-2xl bg-card shadow-sm ring-1 ring-foreground/10">
            <div className="grid gap-5 p-6">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-xs font-medium uppercase tracking-[0.18em] text-muted-foreground">Starting price</p>
                  <p className="font-heading text-4xl leading-tight tabular-nums">
                    {formatMoney(auction.starting_price, auction.currency)}
                  </p>
                </div>
                <StatusBadge status={auction.status} className="shrink-0" />
              </div>

              <dl className="grid grid-cols-2 gap-2.5 text-sm">
                <Fact label="Time" emphasis>
                  <Countdown status={auction.status} startTime={auction.start_time} endTime={auction.end_time} />
                </Fact>
                <Fact label="Sealed bids">{auction.bid_count ?? "Hidden"}</Fact>
                <Fact label="Opens">{formatDateTime(auction.start_time)}</Fact>
                <Fact label="Closes">{formatDateTime(auction.end_time)}</Fact>
              </dl>
            </div>

            <div className="border-t p-6">
              <BidPanel auction={auction} />
            </div>

            <div className="grid gap-2 border-t bg-muted/40 px-6 py-4 text-xs text-muted-foreground">
              <p className="flex items-start gap-2">
                <ShieldCheck className="mt-0.5 size-3.5 shrink-0 text-brass" aria-hidden />
                Nobody, including administrators, can see bid amounts before the auction closes.
              </p>
              <p className="flex items-start gap-2">
                <CalendarClock className="mt-0.5 size-3.5 shrink-0 text-brass" aria-hidden />
                Closing time is enforced by the server clock.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </article>
  );
}

function Fact({ label, children, emphasis }: { label: string; children: React.ReactNode; emphasis?: boolean }) {
  return (
    <div className="grid min-w-0 gap-0.5 rounded-xl bg-muted/50 px-3 py-2.5">
      <dt className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{label}</dt>
      <dd className={emphasis ? "font-semibold tabular-nums" : "tabular-nums"}>{children}</dd>
    </div>
  );
}
