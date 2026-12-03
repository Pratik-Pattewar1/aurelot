"use client";

import { useQuery } from "@tanstack/react-query";

import { authedApi, optionalAuthApi } from "@/lib/api/browser";
import type { AuctionPublic, AuctionPublicDetail, AuctionStatus, Page } from "@/lib/api/types";

export function useAuctions(status?: AuctionStatus) {
  return useQuery({
    queryKey: ["auctions", { status: status ?? "all" }],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "48" });
      if (status) params.set("status", status);
      return optionalAuthApi<Page<AuctionPublic>>(`/auctions?${params}`);
    },
  });
}

export function useAuction(id: string) {
  return useQuery({
    queryKey: ["auctions", "detail", id],
    queryFn: () => authedApi<AuctionPublicDetail>(`/auctions/${encodeURIComponent(id)}`),
  });
}
