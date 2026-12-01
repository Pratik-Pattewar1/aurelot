"use client";

import { ArrowLeft, CalendarClock, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { formatDateTime, formatMoney } from "@/lib/format";

import { useAuction } from "../hooks/use-auctions";
import { Countdown } from "./countdown";
import { StatusBadge } from "./status-badge";

export function AuctionDetail({ id }: { id: string }) {
  const { data: auction, error, isPending, refetch } = useAuction(id);

  const back = (
    <Link
      href="/marketplace"
      className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-4" aria-hidden /> Marketplace
    </Link>
  );

  if (isPending) {
    return (
      <div className="grid gap-6" aria-busy="true">
        {back}
        <Skeleton className="h-10 w-2/3" />
        <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
          <Skeleton className="aspect-[16/10] rounded-2xl" />
          <Skeleton className="h-72 rounded-2xl" />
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
      <header className="grid gap-3">
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <StatusBadge status={auction.status} />
          <span>{auction.category}</span>
          {auction.item_condition && <span>· {auction.item_condition}</span>}
        </div>
        <h1 className="font-heading text-4xl leading-tight tracking-tight sm:text-5xl">{auction.title}</h1>
      </header>

      <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
        <div className="grid content-start gap-6">
          <div className="relative grid aspect-[16/10] place-items-center overflow-hidden rounded-2xl bg-gradient-to-br from-primary/90 to-primary text-primary-foreground">
            <span className="font-heading text-6xl opacity-80">{auction.category}</span>
          </div>
          <section className="grid gap-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">About this item</h2>
            <p className="whitespace-pre-line leading-relaxed">
              {auction.description || "No description provided."}
            </p>
          </section>
        </div>

        <aside className="grid content-start gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10 lg:sticky lg:top-24">
          <div>
            <p className="text-xs uppercase tracking-wider text-muted-foreground">Starting price</p>
            <p className="font-heading text-4xl">{formatMoney(auction.starting_price, auction.currency)}</p>
          </div>

          <dl className="grid gap-2 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-muted-foreground">Time</dt>
              <dd className="font-medium">
                <Countdown status={auction.status} startTime={auction.start_time} endTime={auction.end_time} />
              </dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-muted-foreground">Opens</dt>
              <dd>{formatDateTime(auction.start_time)}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-muted-foreground">Closes</dt>
              <dd>{formatDateTime(auction.end_time)}</dd>
            </div>
            {auction.bid_count !== null && (
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">Sealed bids</dt>
                <dd>{auction.bid_count}</dd>
              </div>
            )}
          </dl>

          <div className="grid gap-2 rounded-xl border border-dashed p-4 text-sm">
            <p className="flex items-center gap-2 font-medium">
              <Lock className="size-4 text-brass" aria-hidden /> Sealed bidding
            </p>
            <p className="text-muted-foreground">
              Secure bid submission with a verifiable receipt is being built in the next release. Amounts
              will stay encrypted until this auction closes.
            </p>
          </div>

          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <ShieldCheck className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            Nobody, including administrators, can see bid amounts before the auction closes.
          </p>
          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <CalendarClock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            Closing time is enforced by the server clock.
          </p>
        </aside>
      </div>
    </article>
  );
}
