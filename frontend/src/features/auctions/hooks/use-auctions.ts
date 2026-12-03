"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { authedApi, optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic, AuctionPublicDetail, AuctionStatus, Page } from "@/lib/api/types";

export const MARKETPLACE_PAGE_SIZE = 16;

/** One numbered marketplace page (server-side pagination: 16 per page, deterministic order). */
export function useAuctions(status: AuctionStatus | undefined, page: number) {
  return useQuery({
    queryKey: ["auctions", { status: status ?? "all", page }],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: String(MARKETPLACE_PAGE_SIZE), offset: String((page - 1) * MARKETPLACE_PAGE_SIZE),
      });
      if (status) params.set("status", status);
      return optionalAuthApi<Page<AuctionPublic>>(`/auctions?${params}`);
    },
    placeholderData: keepPreviousData, // keep the current page visible while the next one loads (no layout jump)
  });
}

export function useAuction(id: string) {
  return useQuery({
    queryKey: ["auctions", "detail", id],
    queryFn: () => authedApi<AuctionPublicDetail>(`/auctions/${encodeURIComponent(id)}`),
  });
}
