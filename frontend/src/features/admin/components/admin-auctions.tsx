"use client";

import { useQuery } from "@tanstack/react-query";

import { EmptyState, ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import { authedApi } from "@/lib/api/browser";
import type { AuctionAdmin, Page } from "@/lib/api/types";
import { formatDateTime, formatMoney } from "@/lib/format";

function useAdminAuctions() {
  return useQuery({
    queryKey: ["admin", "auctions"],
    queryFn: () => authedApi<Page<AuctionAdmin>>("/admin/auctions?limit=100"),
  });
}

export function AdminAuctions() {
  const { data, error, isPending, refetch } = useAdminAuctions();

  if (isPending) {
    return (
      <div className="grid gap-2" aria-busy="true">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-12" />
        ))}
      </div>
    );
  }
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (data.items.length === 0)
    return <EmptyState title="No auctions yet" description="Create the first auction to get started." />;

  const counts = data.items.reduce<Record<string, number>>((acc, a) => {
    acc[a.status] = (acc[a.status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div className="grid gap-6">
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {[
          ["Total", data.total],
          ["Live", counts.live ?? 0],
          ["Upcoming", counts.scheduled ?? 0],
          ["Drafts", counts.draft ?? 0],
        ].map(([label, value]) => (
          <div key={label} className="rounded-2xl bg-card p-5 ring-1 ring-foreground/10">
            <dt className="text-xs uppercase tracking-wider text-muted-foreground">{label}</dt>
            <dd className="font-heading text-4xl">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="overflow-x-auto rounded-2xl ring-1 ring-foreground/10">
        <table className="w-full min-w-[760px] text-sm">
          <caption className="sr-only">All auctions, including drafts</caption>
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
              <tr key={a.id} className="bg-card hover:bg-muted/30">
                <td className="px-4 py-3">
                  <p className="font-medium">{a.title}</p>
                  <p className="text-xs text-muted-foreground">{a.category}</p>
                </td>
                <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(a.starting_price, a.currency)}</td>
                <td className="px-4 py-3 text-right tabular-nums">
                  {a.reserve_price === null ? "—" : formatMoney(a.reserve_price, a.currency)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums">{a.bid_count}</td>
                <td className="px-4 py-3 whitespace-nowrap">{formatDateTime(a.end_time)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        Bid <em>counts</em> only. Amounts remain encrypted and are not visible to administrators before closure.
      </p>
    </div>
  );
}
