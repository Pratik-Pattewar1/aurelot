"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ArrowUpRight, Search, X } from "lucide-react";
import { useState } from "react";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";

import { MARKETPLACE_PAGE_SIZE } from "../hooks/use-auctions";
import { AuctionCard } from "./auction-card";
import { AuctionGridSkeleton } from "./auction-card-skeleton";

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
export const GRID = "grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4";

/** Search box + example queries (Figma "Marketplace / Smart search"). The query lives in the URL. */
export function SmartSearchBar({ query, onSearch, onClear }: {
  query: string; onSearch: (q: string) => void; onClear: () => void;
}) {
  const [draft, setDraft] = useState(query);
  const [prevQuery, setPrevQuery] = useState(query);
  if (query !== prevQuery) {
    // Back/forward navigation changed the URL query: reflect it in the box.
    setPrevQuery(query);
    setDraft(query);
  }

  function run(q: string) {
    const value = q.trim().slice(0, 300);
    setDraft(value);
    if (value) onSearch(value);
    else onClear();
  }

  return (
    <div className="grid gap-4">
      <form onSubmit={(e) => { e.preventDefault(); run(draft); }} role="search"
            className="flex min-w-0 items-center gap-2 rounded-sm border border-plinth bg-paper p-1.5 pl-3 focus-within:outline-2 focus-within:outline-oxblood">
        <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        <input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300}
               aria-label="Describe what you are looking for" placeholder="Describe what you’re looking for…"
               className="h-9 min-w-0 flex-1 bg-transparent text-[15px] outline-none placeholder:text-muted-foreground" />
        {(draft || query) && (
          <button type="button" aria-label="Clear search" onClick={() => { setDraft(""); onClear(); }}
                  className="grid size-8 shrink-0 place-items-center rounded-sm text-muted-foreground hover:bg-stone hover:text-foreground">
            <X className="size-4" aria-hidden />
          </button>
        )}
        <Button type="submit" className="h-10 shrink-0 rounded-sm px-4" disabled={!draft.trim()}>
          Search <ArrowRight aria-hidden />
        </Button>
      </form>
      {!query && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">Try a search</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" onClick={() => run(ex)}
                    className="inline-flex items-center gap-1.5 rounded-sm border border-plinth bg-stone px-3 py-1.5 text-[13px] transition-colors hover:bg-plinth focus-visible:outline-2 focus-visible:outline-oxblood">
              {ex} <ArrowUpRight className="size-3.5" aria-hidden />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Results of a natural-language search, optionally narrowed to one category. */
export function SmartSearchResults({ query, category, page, onClear, onPage, scrollTarget }: {
  query: string; category?: string; page: number;
  onClear: () => void; onPage: (p: number) => void;
  scrollTarget: React.RefObject<HTMLDivElement | null>;
}) {
  const results = useQuery({
    queryKey: ["auctions", "search", query, category ?? null],
    queryFn: () => {
      const sp = new URLSearchParams({ q: query, limit: "50" });
      if (category) sp.set("category", category);
      return optionalAuthApi<SearchResponse>(`/search?${sp}`);
    },
    enabled: query.length > 0,
  });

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

  if (results.isPending) {
    // Same frame as the results: the status line where the result count appears, then one row of
    // card placeholders exactly where the result cards will render.
    return (
      <section className="grid gap-5" aria-label="Search results">
        <p className="flex min-h-7 items-center text-sm text-muted-foreground" aria-live="polite">Searching for “{query}”…</p>
        <AuctionGridSkeleton grid={GRID} label="Loading search results" />
      </section>
    );
  }
  if (results.error) return <ErrorState error={results.error} onRetry={() => results.refetch()} />;

  return (
    <section className="grid gap-5" aria-label="Search results">
      <div ref={scrollTarget} className="flex scroll-mt-28 flex-wrap items-center gap-2 text-sm" aria-live="polite">
        <span className="text-muted-foreground">
          {items.length} result{items.length === 1 ? "" : "s"} for “{query}” ·{" "}
          {results.data.mode === "semantic" ? "matched by meaning" : results.data.mode === "keyword" ? "keyword match" : "filters only"}
        </span>
        {chips.map((c) => <span key={c} className="rounded-sm bg-stone px-2 py-0.5 text-[13px] font-medium">{c}</span>)}
        <Button type="button" variant="ghost" size="sm" className="h-7 gap-1 text-[13px] text-oxblood" onClick={onClear}>
          <X className="size-3.5" aria-hidden /> Clear search
        </Button>
      </div>
      {items.length === 0 ? (
        <div className="grid justify-items-center gap-3">
          <EmptyState title="No matching auctions" description="Try fewer words, a broader price range or another category." />
          <Button type="button" variant="outline" onClick={onClear}><X aria-hidden /> Clear search and show all auctions</Button>
        </div>
      ) : (
        <>
          <div className={GRID}>
            {shown.map((a, n) => <AuctionCard key={a.id} auction={a} priority={n < 4} />)}
          </div>
          <Pagination page={current} pages={pages} label="Search result pages" onChange={onPage} />
        </>
      )}
    </section>
  );
}
