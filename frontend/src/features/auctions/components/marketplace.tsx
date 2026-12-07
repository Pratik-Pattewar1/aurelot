"use client";

import { ChevronDown } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { PageIntro } from "@/components/layout/page-intro";
import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { AuctionStatus } from "@/lib/api/types";
import { CATEGORIES, isCategory } from "@/lib/categories";
import { cn } from "@/lib/utils";

import { MARKETPLACE_PAGE_SIZE, useAuctions, useCategories } from "../hooks/use-auctions";
import { AuctionCard } from "./auction-card";
import { GRID, SmartSearchBar, SmartSearchResults } from "./smart-search";

const FILTERS: { label: string; value?: AuctionStatus }[] = [
  { label: "All" },
  { label: "Live", value: "live" },
  { label: "Upcoming", value: "scheduled" },
  { label: "Closed", value: "closed" },
];
const STATUSES = new Set(["live", "scheduled", "closed"]);

type Intro = Pick<React.ComponentProps<typeof PageIntro>, "crumbs" | "title" | "description" | "aside">;
type Nav = { q?: string; status?: AuctionStatus; category?: string; page?: number };

/**
 * Marketplace state lives in the URL (?q=, ?status=, ?category=, ?page=), so pages are linkable
 * and back/forward move between filters. Changing search, status or category restarts at page 1.
 * The category filter only narrows the public listing (the API always applies the public-status rule).
 */
export function Marketplace({ intro }: { intro: Intro }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const q = (params.get("q") ?? "").trim();
  const rawStatus = params.get("status");
  const status = rawStatus && STATUSES.has(rawStatus) ? (rawStatus as AuctionStatus) : undefined;
  const rawCategory = params.get("category");
  const category = isCategory(rawCategory) ? rawCategory : undefined;
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
  const gridTop = useRef<HTMLDivElement>(null);
  const categories = useCategories();
  const options = categories.data?.items ?? [...CATEGORIES];

  function navigate(next: Nav, scroll = false) {
    const sp = new URLSearchParams();
    if (next.q) sp.set("q", next.q);
    if (next.status) sp.set("status", next.status);
    if (next.category) sp.set("category", next.category);
    if (next.page && next.page > 1) sp.set("page", String(next.page));
    router.push(sp.size ? `${pathname}?${sp}` : pathname, { scroll: false });
    if (scroll) requestAnimationFrame(() => gridTop.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  const { data, error, isPending, refetch, isFetching, isPlaceholderData } = useAuctions(status, page, category);
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / MARKETPLACE_PAGE_SIZE));

  // A page number beyond the end (e.g. after listings closed) falls back to the last page.
  useEffect(() => {
    if (data && !q && page > pages) navigate({ status, category, page: pages });
  });

  const first = !data || total === 0 ? 0 : data.offset + 1;
  const last = !data ? 0 : data.offset + data.items.length;

  const categorySelect = (
    <label className="flex items-center gap-3 text-sm">
      <span className="text-muted-foreground">Category</span>
      <span className="relative">
        <select
          value={category ?? ""}
          onChange={(e) => navigate({ q, status, category: e.target.value || undefined, page: 1 })}
          className="h-10 min-w-48 appearance-none rounded-sm border border-plinth bg-paper pl-3 pr-9 text-sm focus-visible:outline-2 focus-visible:outline-oxblood"
          aria-label="Filter by category"
        >
          <option value="">All categories</option>
          {options.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
      </span>
    </label>
  );

  return (
    <>
      <PageIntro {...intro}>
        <SmartSearchBar query={q} onSearch={(value) => navigate({ q: value, category, page: 1 })} onClear={() => navigate({ category })} />
      </PageIntro>

      <div className="page-container grid gap-6 py-8">
        <div ref={gridTop} className="flex scroll-mt-28 flex-wrap items-center gap-x-6 gap-y-3 border-b border-plinth pb-5">
          {!q && (
            <div role="group" aria-label="Filter by status" className="inline-flex rounded-sm bg-stone p-1">
              {FILTERS.map((f) => (
                <button
                  key={f.label}
                  type="button"
                  aria-pressed={status === f.value}
                  onClick={() => navigate({ status: f.value, category, page: 1 })}
                  className={cn(
                    "min-w-16 rounded-sm px-4 py-2 text-sm font-medium transition-colors hover:bg-plinth focus-visible:outline-2 focus-visible:outline-oxblood sm:min-w-20",
                    status === f.value && "bg-carbon text-white hover:bg-carbon",
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
          )}
          {categorySelect}
        </div>

        {q ? (
          <SmartSearchResults
            query={q}
            category={category}
            page={page}
            onClear={() => navigate({ category })}
            onPage={(p) => navigate({ q, category, page: p }, true)}
            scrollTarget={gridTop}
          />
        ) : (
          <>
            {data && (
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <p aria-live="polite">
                  {isFetching && !isPlaceholderData ? "Refreshing…" : total === 0 ? "No auctions" : `Showing ${first}–${last} of ${total} auctions`}
                  {category && <span className="text-muted-foreground"> in {category}</span>}
                </p>
              </div>
            )}
            {isPending ? (
              <div className={GRID} aria-busy="true" aria-label="Loading auctions">
                {Array.from({ length: 8 }).map((_, i) => (
                  <div key={i} className="overflow-hidden rounded-sm border border-plinth">
                    <Skeleton className="aspect-[16/10] rounded-none" />
                    <div className="grid gap-3 p-4">
                      <Skeleton className="h-5 w-3/4" />
                      <Skeleton className="h-8 w-1/2" />
                    </div>
                  </div>
                ))}
              </div>
            ) : error ? (
              <ErrorState error={error} onRetry={() => refetch()} />
            ) : data.items.length === 0 ? (
              <EmptyState
                title={category ? `No ${category} auctions here yet` : "No auctions here yet"}
                description={category ? "Try another category or clear the filter." : "Published auctions appear in this marketplace."}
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
                            onChange={(p) => navigate({ status, category, page: p }, true)} />
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}
