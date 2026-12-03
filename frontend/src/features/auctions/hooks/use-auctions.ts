"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { authedApi, optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic, AuctionPublicDetail, AuctionStatus, Page } from "@/lib/api/types";

export const MARKETPLACE_PAGE_SIZE = 24;

/** Paged marketplace listing: 24 cards per page, so 100+ listings never load all images at once. */
export function useAuctions(status?: AuctionStatus) {
  return useInfiniteQuery({
    queryKey: ["auctions", { status: status ?? "all" }],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: String(MARKETPLACE_PAGE_SIZE), offset: String(pageParam) });
      if (status) params.set("status", status);
      return optionalAuthApi<Page<AuctionPublic>>(`/auctions?${params}`);
    },
    getNextPageParam: (last) => {
      const next = last.offset + last.items.length;
      return last.items.length > 0 && next < last.total ? next : undefined;
    },
  });
}

export function useAuction(id: string) {
  return useQuery({
    queryKey: ["auctions", "detail", id],
    queryFn: () => authedApi<AuctionPublicDetail>(`/auctions/${encodeURIComponent(id)}`),
  });
}
