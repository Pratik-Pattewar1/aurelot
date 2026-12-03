"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { authedApi } from "@/lib/api/browser";

export interface BidReceipt {
  auction_id: string;
  bid_id: string;
  revision: number;
  commitment: string;
  submitted_at: string;
  first_submitted_at: string;
  duplicate: boolean;
}

export interface RevealedBid {
  commitment: string;
  amount: number | null;
  nonce: string | null;
  verified: boolean;
  invalid_reason: string | null;
  is_winner: boolean;
}

export interface AuctionResult {
  auction_id: string;
  outcome: "winner" | "reserve_not_met" | "no_valid_bids" | "no_bids";
  clearing_price: number | null;
  currency: string;
  total_bids: number;
  valid_bids: number;
  reserve_met: boolean;
  commitments_root: string | null;
  finalized_at: string;
  bids: RevealedBid[];
  my_result: { commitment: string; amount: number | null; verified: boolean; rank: number | null; won: boolean } | null;
}

export interface AdminResultSummary {
  unique_bidders: number;
  valid_bids: number;
  total_submissions: number;
  total_revisions: number;
  highest_valid_bid: number | null;
  second_highest_valid_bid: number | null;
  winning_bid: number | null;
  reserve_price: number | null;
  reserve_met: boolean;
  closed_early_by_admin: boolean;
}

export interface AdminAuctionResult extends AuctionResult {
  winner_id: string | null;
  winner_name: string | null;
  winner_email: string | null;
  bids: (RevealedBid & {
    bidder_id: string; bidder_name: string; bidder_email: string | null; revision: number; submitted_at: string;
  })[];
  summary: AdminResultSummary;
}

export interface AppNotification {
  id: string;
  type: string;
  payload: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}

const enc = encodeURIComponent;

export function useMyBid(auctionId: string, enabled = true) {
  return useQuery({
    queryKey: ["bids", "mine", auctionId],
    queryFn: () => authedApi<{ bid: BidReceipt | null }>(`/auctions/${enc(auctionId)}/my-bid`),
    enabled,
  });
}

export function useSubmitBid(auctionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { amount: number; nonce: string; commitment: string }) =>
      authedApi<BidReceipt>(`/auctions/${enc(auctionId)}/bid`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (receipt) => {
      qc.setQueryData(["bids", "mine", auctionId], { bid: receipt });
      void qc.invalidateQueries({ queryKey: ["auctions"] }); // bid count
    },
  });
}

export function useResults(auctionId: string, enabled: boolean, pollWhileClosing: boolean) {
  return useQuery({
    queryKey: ["results", auctionId],
    queryFn: () => authedApi<AuctionResult>(`/auctions/${enc(auctionId)}/results`),
    enabled,
    retry: false,
    refetchInterval: (q) => (pollWhileClosing && q.state.status !== "success" ? 5000 : false),
  });
}

export function useAdminResults(auctionId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["admin", "results", auctionId],
    queryFn: () => authedApi<AdminAuctionResult>(`/admin/auctions/${enc(auctionId)}/results`),
    enabled,
    retry: false,
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () => authedApi<AppNotification[]>("/me/notifications"),
    refetchInterval: 120_000, // safety net only; Realtime pushes changes instantly
  });
}

export function useMarkNotificationRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => authedApi<void>(`/me/notifications/${enc(id)}/read`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
}
