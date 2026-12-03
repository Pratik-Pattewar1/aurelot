"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { AuctionStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { MARKETPLACE_PAGE_SIZE, useAuctions } from "../hooks/use-auctions";
import { AuctionCard } from "./auction-card";
import { SmartSearch } from "./smart-search";

const FILTERS: { label: string; value?: AuctionStatus }[] = [
  { label: "All" },
  { label: "Live", value: "live" },
  { label: "Upcoming", value: "scheduled" },
  { label: "Closed", value: "closed" },
];
const STATUSES = new Set(["live", "scheduled", "closed"]);
export const GRID = "grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4";

/**
 * Marketplace state lives in the URL (?q=, ?status=, ?page=), so pages are linkable and the
 * browser's back/forward buttons move between pages and filters. Changing the search or the
 * status filter starts again at page 1.
 */
export function Marketplace() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const q = (params.get("q") ?? "").trim();
  const rawStatus = params.get("status");
  const status = rawStatus && STATUSES.has(rawStatus) ? (rawStatus as AuctionStatus) : undefined;
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
  const gridTop = useRef<HTMLDivElement>(null);

  function navigate(next: { q?: string; status?: AuctionStatus; page?: number }, scroll = false) {
    const sp = new URLSearchParams();
    if (next.q) sp.set("q", next.q);
    if (next.status) sp.set("status", next.status);
    if (next.page && next.page > 1) sp.set("page", String(next.page));
    router.push(sp.size ? `${pathname}?${sp}` : pathname, { scroll: false });
    if (scroll) requestAnimationFrame(() => gridTop.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  const { data, error, isPending, refetch, isFetching, isPlaceholderData } = useAuctions(status, page);
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / MARKETPLACE_PAGE_SIZE));

  // A page number beyond the end (e.g. after listings closed) falls back to the last page.
  useEffect(() => {
    if (data && !q && page > pages) navigate({ status, page: pages });
  });

  // The range describes the listings actually on screen (while the next page loads, the previous
  // page stays visible and so does its range).
  const first = !data || total === 0 ? 0 : data.offset + 1;
  const last = !data ? 0 : data.offset + data.items.length;

  return (
    <section className="grid gap-6">
      <SmartSearch
        query={q}
        page={page}
        onSearch={(value) => navigate({ q: value, status, page: 1 })}
        onClear={() => navigate({})}
        onPage={(p) => navigate({ q, status, page: p }, true)}
        scrollTarget={gridTop}
      />
      {!q && (
      <>
      <div ref={gridTop} className="flex scroll-mt-24 flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter by status" className="inline-flex rounded-full bg-muted p-1">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              type="button"
              aria-pressed={status === f.value}
              onClick={() => navigate({ status: f.value, page: 1 })}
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
            {isFetching && !isPlaceholderData ? "Refreshing…" : total === 0 ? "0 auctions" : `Showing ${first}–${last} of ${total} auctions`}
          </p>
        )}
      </div>

      {isPending ? (
        <div className={GRID} aria-busy="true" aria-label="Loading auctions">
          {Array.from({ length: 8 }).map((_, i) => (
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
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No auctions here yet"
          description="When an administrator publishes an auction it will appear in this marketplace."
        />
      ) : (
        <>
          <div className={cn(GRID, isPlaceholderData && "opacity-60 transition-opacity")} aria-busy={isPlaceholderData}>
            {data.items.map((auction, i) => (
              // The first row is above the fold: load those photos first; the rest lazy-load.
              <AuctionCard key={auction.id} auction={auction} priority={i < 4} />
            ))}
          </div>
          <Pagination page={Math.min(page, pages)} pages={pages} label="Marketplace pages"
                      onChange={(p) => navigate({ status, page: p }, true)} />
        </>
      )}
      </>
      )}
    </section>
  );
}
