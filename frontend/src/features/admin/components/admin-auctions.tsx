"use client";

import { ImageOff, Search } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import type { AuctionStatus } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ADMIN_PAGE_SIZE, useAdminAuctions } from "../api";

const TABS: { label: string; value?: AuctionStatus }[] = [
  { label: "All" },
  { label: "Drafts", value: "draft" },
  { label: "Scheduled", value: "scheduled" },
  { label: "Live", value: "live" },
  { label: "Closing", value: "closing" },
  { label: "Closed", value: "closed" },
  { label: "Cancelled", value: "cancelled" },
];

export function AdminAuctions() {
  const [status, setStatus] = useState<AuctionStatus | undefined>();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const q = useDeferredValue(search.trim());
  const { data, error, isPending, isFetching, refetch } = useAdminAuctions({ status, q: q || undefined, page });
  const pages = data ? Math.max(1, Math.ceil(data.total / ADMIN_PAGE_SIZE)) : 1;

  return (
    <div className="grid min-w-0 grid-cols-1 gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-2">
          {TABS.map((t) => (
            <button
              key={t.label}
              type="button"
              aria-pressed={status === t.value}
              onClick={() => { setStatus(t.value); setPage(1); }}
              className={cn(
                "h-12 rounded-sm border px-3 text-[15px] transition-colors focus-visible:outline-2 focus-visible:outline-oxblood",
                status === t.value ? "border-carbon bg-carbon text-white" : "border-plinth bg-paper hover:bg-plinth/50",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-72">
          <input
            type="search"
            aria-label="Search by title"
            placeholder="Search titles"
            value={search}
            maxLength={100}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="h-12 w-full rounded-sm border border-plinth bg-paper pl-3 pr-10 text-[15px] outline-none placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-oxblood"
          />
          <Search className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-oxblood" aria-hidden />
        </div>
      </div>

      {isPending ? (
        <div className="grid gap-2" aria-busy="true">
          {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data.items.length === 0 && page > 1 ? (
        // Auctions disappeared while a later page was open (deleted or filtered away).
        <div className="grid justify-items-start gap-3 rounded-sm border border-plinth bg-paper p-6">
          <p className="font-medium">This page no longer has any auctions.</p>
          <button type="button" onClick={() => setPage(1)} className="text-[15px] font-medium text-oxblood hover:underline">
            Go to the first page
          </button>
        </div>
      ) : data.items.length === 0 ? (
        <EmptyState
          title={q || status ? "No auctions match these filters" : "No auctions yet"}
          description={q || status ? "Try another status or search term." : "Create the first auction to get started."}
        />
      ) : (
        <div className={cn("grid gap-4 transition-opacity", isFetching && "opacity-70")}>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            Showing {(Math.min(page, pages) - 1) * ADMIN_PAGE_SIZE + 1}–{(Math.min(page, pages) - 1) * ADMIN_PAGE_SIZE + data.items.length} of {data.total} auctions
          </p>
          {/* Small screens: one card per auction. */}
          <ul className="grid gap-3 lg:hidden">
            {data.items.map((a) => (
              <li key={a.id} className="relative grid gap-3 rounded-sm border border-plinth bg-paper p-4">
                <div className="flex items-start gap-3">
                  <Thumb url={a.primary_image_url} />
                  <div className="grid min-w-0 gap-1">
                    <Link href={`/admin/auctions/${a.id}`} className="font-medium after:absolute after:inset-0 focus-visible:outline-none">{a.title}</Link>
                    <p className="text-sm text-muted-foreground">{a.category}{a.is_demo && " · Demo"}</p>
                  </div>
                </div>
                <dl className="grid grid-cols-2 gap-2 text-sm">
                  <div><dt className="eyebrow text-[11px] text-muted-foreground">Status</dt><dd className="mt-1"><StatusBadge status={a.status} /></dd></div>
                  <div><dt className="eyebrow text-[11px] text-muted-foreground">Starting price</dt><dd className="mt-1 tabular-nums">{formatMoney(a.starting_price, a.currency)}</dd></div>
                  <div><dt className="eyebrow text-[11px] text-muted-foreground">Closes</dt><dd className="mt-1">{formatDateTime(a.end_time)}</dd></div>
                  <div><dt className="eyebrow text-[11px] text-muted-foreground">Sealed bids</dt><dd className="mt-1 font-mono">{a.bid_count}</dd></div>
                </dl>
                <span className="text-sm font-medium text-oxblood">Manage →</span>
              </li>
            ))}
          </ul>

          <div className="hidden overflow-x-auto rounded-sm border border-plinth bg-paper lg:block">
            <table className="w-full min-w-[980px] text-[15px]">
              <caption className="sr-only">Auctions ({data.total})</caption>
              <thead className="border-b border-plinth text-left font-mono text-[13px] uppercase tracking-[0.06em] text-carbon/80">
                <tr>
                  <th scope="col" className="px-3 py-4 font-normal">Auction</th>
                  <th scope="col" className="px-3 py-4 font-normal">Status</th>
                  <th scope="col" className="px-3 py-4 font-normal">Starting price</th>
                  <th scope="col" className="px-3 py-4 font-normal">Reserve</th>
                  <th scope="col" className="px-3 py-4 font-normal">Opens</th>
                  <th scope="col" className="px-3 py-4 font-normal">Closes</th>
                  <th scope="col" className="px-3 py-4 font-normal">Sealed bids</th>
                  <th scope="col" className="px-3 py-4 text-right font-normal">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-plinth">
                {data.items.map((a) => (
                  <tr key={a.id} className="relative transition-colors hover:bg-stone/60 focus-within:bg-stone/60">
                    <td className="px-3 py-3">
                      <div className="flex items-center gap-3">
                        <Thumb url={a.primary_image_url} />
                        <div className="min-w-0">
                          <p className="font-medium">{a.title}</p>
                          <p className="text-sm text-muted-foreground">
                            {a.category}
                            {a.is_demo && (
                              <span className="ml-2 rounded-sm bg-stone px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide"
                                    title="Demonstration catalogue listing (seed_catalog.py)">Demo</span>
                            )}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3"><StatusBadge status={a.status} /></td>
                    <td className="px-3 py-3 tabular-nums">{formatMoney(a.starting_price, a.currency)}</td>
                    <td className="px-3 py-3 tabular-nums text-muted-foreground">{a.reserve_price === null ? "—" : formatMoney(a.reserve_price, a.currency)}</td>
                    <td className="whitespace-nowrap px-3 py-3 text-sm">{formatDateTime(a.start_time)}</td>
                    <td className="whitespace-nowrap px-3 py-3 text-sm">{formatDateTime(a.end_time)}</td>
                    <td className="px-3 py-3 font-mono">{a.bid_count}</td>
                    <td className="px-3 py-3 text-right">
                      {/* Stretched link: the whole row is clickable, one tab stop per row. */}
                      <Link href={`/admin/auctions/${a.id}`} aria-label={`Manage ${a.title}`}
                            className="whitespace-nowrap font-medium text-oxblood after:absolute after:inset-0 hover:underline focus-visible:outline-none">
                        Manage →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={Math.min(page, pages)} pages={pages} label="Auction pages"
                      onChange={(p) => { setPage(p); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
        </div>
      )}
      <p className="text-xs text-muted-foreground">
        Bid <em>counts</em> only. Amounts remain encrypted and are not visible to administrators before closure.
      </p>
    </div>
  );
}

function Thumb({ url }: { url: string | null }) {
  return (
    <div className="relative grid size-13 shrink-0 place-items-center overflow-hidden rounded-sm bg-stone">
      {url ? <Image src={url} alt="" fill sizes="52px" className="object-cover" />
        : <span className="font-mono text-[11px] leading-tight text-muted-foreground"><ImageOff className="sr-only" aria-hidden />NO<br />PHOTO</span>}
    </div>
  );
}
