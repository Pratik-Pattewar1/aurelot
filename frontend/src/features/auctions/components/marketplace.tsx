"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { EmptyState, ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { AuctionStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { useAuctions } from "../hooks/use-auctions";
import { AuctionCard } from "./auction-card";
import { SmartSearch } from "./smart-search";

const FILTERS: { label: string; value?: AuctionStatus }[] = [
  { label: "All" },
  { label: "Live", value: "live" },
  { label: "Upcoming", value: "scheduled" },
  { label: "Closed", value: "closed" },
];

export function Marketplace() {
  const [status, setStatus] = useState<AuctionStatus | undefined>();
  const { data, error, isPending, refetch, isFetching, isFetchingNextPage, hasNextPage, fetchNextPage } = useAuctions(status);
  const items = data?.pages.flatMap((p) => p.items) ?? [];
  const total = data?.pages[0]?.total ?? 0;
  const [searching, setSearching] = useState(false);
  const qc = useQueryClient();

  return (
    <section className="grid gap-6">
      <SmartSearch onActiveChange={setSearching} onClear={() => { setStatus(undefined); void qc.invalidateQueries({ queryKey: ["auctions"] }); }} />
      {!searching && (
      <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter by status" className="inline-flex rounded-full bg-muted p-1">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              type="button"
              aria-pressed={status === f.value}
              onClick={() => setStatus(f.value)}
              className={cn(
                "rounded-full px-4 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                status === f.value && "bg-background text-foreground shadow-sm",
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
        {data && (
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {isFetching && !isFetchingNextPage ? "Refreshing…" : `${total} ${total === 1 ? "auction" : "auctions"}`}
          </p>
        )}
      </div>

      {isPending ? (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true" aria-label="Loading auctions">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="overflow-hidden rounded-2xl ring-1 ring-foreground/10">
              <Skeleton className="aspect-[4/3] rounded-none" />
              <div className="grid gap-3 p-5">
                <Skeleton className="h-5 w-3/4" />
                <Skeleton className="h-4 w-1/3" />
                <Skeleton className="h-8 w-1/2" />
              </div>
            </div>
          ))}
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No auctions here yet"
          description="When an administrator publishes an auction it will appear in this marketplace."
        />
      ) : (
        <>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((auction) => (
              <AuctionCard key={auction.id} auction={auction} />
            ))}
          </div>
          <div className="grid justify-items-center gap-2">
            <p className="text-xs text-muted-foreground">Showing {items.length} of {total}</p>
            {hasNextPage && (
              <Button variant="outline" onClick={() => void fetchNextPage()} disabled={isFetchingNextPage}>
                {isFetchingNextPage ? "Loading…" : "Load more auctions"}
              </Button>
            )}
          </div>
        </>
      )}
      </>
      )}
    </section>
  );
}
