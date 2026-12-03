"use client";

import { useQuery } from "@tanstack/react-query";
import { Search, Sparkles, X } from "lucide-react";
import { useState } from "react";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";

import { MARKETPLACE_PAGE_SIZE } from "../hooks/use-auctions";
import { AuctionCard } from "./auction-card";

interface SearchResponse {
  query: string;
  mode: "semantic" | "keyword" | "filters";
  interpreted: {
    text: string; min_price: number | null; max_price: number | null; ending_before: string | null;
    statuses: string[]; categories: string[]; notes: string[];
  };
  items: (AuctionPublic & { relevance: number | null })[];
}

const EXAMPLES = [
  "Vintage cameras under ₹10,000 ending this week",
  "Handmade textiles and collectibles",
  "Electronics currently available for bidding",
];
const STATUS_LABEL: Record<string, string> = { live: "Live", scheduled: "Upcoming", closed: "Closed", closing: "Closing" };
const GRID = "grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4";

/** Natural-language search. The query and page live in the URL (owned by the marketplace). */
export function SmartSearch({ query, page, onSearch, onClear, onPage, scrollTarget }: {
  query: string; page: number;
  onSearch: (q: string) => void; onClear: () => void; onPage: (p: number) => void;
  scrollTarget: React.RefObject<HTMLDivElement | null>;
}) {
  const [draft, setDraft] = useState(query);
  const [prevQuery, setPrevQuery] = useState(query);
  if (query !== prevQuery) {
    // Back/forward navigation changed the URL query: reflect it in the box.
    setPrevQuery(query);
    setDraft(query);
  }
  const results = useQuery({
    queryKey: ["auctions", "search", query],
    queryFn: () => optionalAuthApi<SearchResponse>(`/search?q=${encodeURIComponent(query)}&limit=50`),
    enabled: query.length > 0,
  });

  function run(q: string) {
    const value = q.trim().slice(0, 300);
    setDraft(value);
    if (value) onSearch(value);
    else onClear();
  }

  /** Clear query + semantic filters and restore the full marketplace (status "All", page 1). */
  function clear() {
    setDraft("");
    onClear();
  }

  const i = results.data?.interpreted;
  const chips = i ? [
    ...(i.max_price !== null ? [`Starting price ≤ ${formatMoney(i.max_price)}`] : []),
    ...(i.min_price !== null ? [`Starting price ≥ ${formatMoney(i.min_price)}`] : []),
    ...(i.ending_before ? [`Ends by ${formatDateTime(i.ending_before)}`] : []),
    ...i.statuses.map((s) => STATUS_LABEL[s] ?? s),
    ...i.categories,
  ] : [];
  const items = results.data?.items ?? [];
  const pages = Math.max(1, Math.ceil(items.length / MARKETPLACE_PAGE_SIZE));
  const current = Math.min(page, pages);
  const shown = items.slice((current - 1) * MARKETPLACE_PAGE_SIZE, current * MARKETPLACE_PAGE_SIZE);

  return (
    <section className="grid gap-4" aria-label="Search auctions">
      <form onSubmit={(e) => { e.preventDefault(); run(draft); }} className="flex min-w-0 gap-2" role="search">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300} aria-label="Describe what you are looking for"
                 placeholder="Try: vintage cameras under ₹10,000 ending this week" className="h-11 pl-9 pr-9" />
          {(draft || query) && (
            <button type="button" aria-label="Clear search" onClick={clear}
                    className="absolute right-2 top-1/2 grid size-7 -translate-y-1/2 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground">
              <X className="size-4" aria-hidden />
            </button>
          )}
        </div>
        <Button type="submit" className="h-11 px-4" disabled={!draft.trim()}><Sparkles aria-hidden /> Search</Button>
      </form>

      {!query && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>Examples:</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" onClick={() => run(ex)}
                    className="rounded-full px-2.5 py-1 ring-1 ring-border transition-colors hover:bg-muted hover:text-foreground">
              {ex}
            </button>
          ))}
        </div>
      )}

      {query && (
        results.isPending ? (
          <div className={GRID} aria-busy="true">
            {Array.from({ length: 4 }).map((_, n) => <Skeleton key={n} className="h-80 rounded-2xl" />)}
          </div>
        ) : results.error ? (
          <ErrorState error={results.error} onRetry={() => results.refetch()} />
        ) : (
          <div className="grid gap-4">
            <div ref={scrollTarget} className="flex scroll-mt-24 flex-wrap items-center gap-2 text-xs" aria-live="polite">
              <span className="text-muted-foreground">
                {items.length} result{items.length === 1 ? "" : "s"} ·{" "}
                {results.data.mode === "semantic" ? "matched by meaning" : results.data.mode === "keyword" ? "keyword match (semantic search unavailable)" : "filters only"}
              </span>
              {chips.map((c) => <span key={c} className="rounded-full bg-muted px-2.5 py-0.5 font-medium">{c}</span>)}
              <Button type="button" variant="ghost" size="sm" className="h-7 gap-1 text-xs" onClick={clear}>
                <X className="size-3.5" aria-hidden /> Clear search
              </Button>
            </div>
            {items.length === 0 ? (
              <div className="grid justify-items-center gap-3">
                <EmptyState title="No matching auctions" description="Try fewer words or a broader price range." />
                <Button type="button" variant="outline" onClick={clear}><X aria-hidden /> Clear search and show all auctions</Button>
              </div>
            ) : (
              <>
                <div className={GRID}>
                  {shown.map((a, n) => <AuctionCard key={a.id} auction={a} priority={n < 4} />)}
                </div>
                <Pagination page={current} pages={pages} label="Search result pages" onChange={onPage} />
              </>
            )}
          </div>
        )
      )}
    </section>
  );
}
