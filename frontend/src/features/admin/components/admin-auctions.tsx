"use client";

import { ImageOff, Search } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { EmptyState, ErrorState } from "@/components/query-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import type { AuctionStatus } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useAdminAuctions } from "../api";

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
  const q = useDeferredValue(search.trim());
  const { data, error, isPending, isFetching, refetch } = useAdminAuctions({ status, q: q || undefined });

  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-1 rounded-2xl bg-muted p-1">
          {TABS.map((t) => (
            <button
              key={t.label}
              type="button"
              aria-pressed={status === t.value}
              onClick={() => setStatus(t.value)}
              className={cn(
                "rounded-xl px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                status === t.value && "bg-background font-medium text-foreground shadow-sm",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            type="search"
            aria-label="Search by title"
            placeholder="Search titles"
            value={search}
            maxLength={100}
            onChange={(e) => setSearch(e.target.value)}
            className="h-10 pl-9"
          />
        </div>
      </div>

      {isPending ? (
        <div className="grid gap-2" aria-busy="true">
          {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data.items.length === 0 ? (
        <EmptyState
          title={q || status ? "No auctions match these filters" : "No auctions yet"}
          description={q || status ? "Try another status or search term." : "Create the first auction to get started."}
        />
      ) : (
        <div className={cn("overflow-x-auto rounded-2xl ring-1 ring-foreground/10 transition-opacity", isFetching && "opacity-70")}>
          <table className="w-full min-w-[820px] text-sm">
            <caption className="sr-only">Auctions ({data.total})</caption>
            <thead className="bg-muted/60 text-left text-xs uppercase tracking-wider text-muted-foreground">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">Auction</th>
                <th scope="col" className="px-4 py-3 font-medium">Status</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Start price</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Reserve</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Sealed bids</th>
                <th scope="col" className="px-4 py-3 font-medium">Closes</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.items.map((a) => (
                <tr key={a.id} className="relative bg-card transition-colors hover:bg-muted/40 focus-within:bg-muted/40">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-3">
                      <div className="relative size-11 shrink-0 overflow-hidden rounded-lg bg-muted">
                        {a.primary_image_url ? (
                          <Image src={a.primary_image_url} alt="" fill sizes="44px" className="object-cover" />
                        ) : (
                          <ImageOff className="absolute inset-0 m-auto size-4 text-muted-foreground" aria-hidden />
                        )}
                      </div>
                      <div className="min-w-0">
                        {/* Stretched link: the whole row is clickable, one tab stop per row. */}
                        <Link href={`/admin/auctions/${a.id}`} className="font-medium after:absolute after:inset-0 focus-visible:outline-none">
                          {a.title}
                        </Link>
                        <p className="text-xs text-muted-foreground">
                          {a.category}
                          {a.is_demo && (
                            <span className="ml-2 rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide"
                                  title="Demonstration catalogue listing (seed_catalog.py)">Demo</span>
                          )}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatMoney(a.starting_price, a.currency)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {a.reserve_price === null ? "—" : formatMoney(a.reserve_price, a.currency)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{a.bid_count}</td>
                  <td className="whitespace-nowrap px-4 py-3">{formatDateTime(a.end_time)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-muted-foreground">
        Bid <em>counts</em> only. Amounts remain encrypted and are not visible to administrators before closure.
      </p>
    </div>
  );
}
