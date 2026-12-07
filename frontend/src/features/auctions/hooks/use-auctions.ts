"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic, AuctionPublicDetail, AuctionStatus, Page } from "@/lib/api/types";

export const MARKETPLACE_PAGE_SIZE = 16;

/** One numbered marketplace page (server-side pagination: 16 per page, deterministic order). */
export function useAuctions(status: AuctionStatus | undefined, page: number, category?: string) {
  return useQuery({
    queryKey: ["auctions", { status: status ?? "all", page, category: category ?? null }],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: String(MARKETPLACE_PAGE_SIZE), offset: String((page - 1) * MARKETPLACE_PAGE_SIZE),
      });
      if (status) params.set("status", status);
      if (category) params.set("category", category);
      return optionalAuthApi<Page<AuctionPublic>>(`/auctions?${params}`);
    },
    placeholderData: keepPreviousData, // keep the current page visible while the next one loads (no layout jump)
  });
}

/** The 17 canonical categories (GET /auctions/categories). No counts: none are invented. */
export function useCategories() {
  return useQuery({
    queryKey: ["auctions", "categories"],
    queryFn: () => optionalAuthApi<{ items: string[] }>("/auctions/categories"),
    staleTime: 60 * 60_000,
  });
}

/** Public auction detail: readable without signing in (no reserve price, no bid data). */
export function useAuction(id: string) {
  return useQuery({
    queryKey: ["auctions", "detail", id],
    queryFn: () => optionalAuthApi<AuctionPublicDetail>(`/auctions/${encodeURIComponent(id)}`),
  });
}
