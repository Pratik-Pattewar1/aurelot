"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { authedApi } from "@/lib/api/browser";
import type { AuctionStatus, Page } from "@/lib/api/types";

export interface BidReceipt {
  auction_id: string;
  bid_id: string;
  revision: number;
  commitment: string;
  submitted_at: string;
  first_submitted_at: string;
  duplicate: boolean;
  /** The current revision was withdrawn (still live: a new sealed bid can replace it). */
  withdrawn: boolean;
  withdrawn_at: string | null;
}

export interface WithdrawalReceipt {
  auction_id: string;
  bid_id: string;
  withdrawn_revision: number;
  commitment: string;
  withdrawn_at: string;
  revisions_remaining: number;
}

export type BidEventType = "submitted" | "revised" | "withdrawn" | "resubmitted";

export interface MyBidEvent {
  event: BidEventType;
  revision: number;
  commitment: string;
  occurred_at: string;
}

export interface MyBidHistory {
  auction_id: string;
  bid_id: string;
  events: MyBidEvent[];
}

export type AuctionOutcome = "winner" | "reserve_not_met" | "no_valid_bids" | "no_bids";

/** Your own result, present only after official closure. Never another bidder's data. */
export interface MyBidOutcome {
  outcome: AuctionOutcome;
  won: boolean;
  my_amount: number | null;
  my_rank: number | null;
  my_bid_verified: boolean | null;
  clearing_price: number | null;
  finalized_at: string;
}

/** One row of My Bids. Before closure it never carries an amount (the server cannot decrypt it). */
export interface MyBidSummary {
  auction_id: string;
  title: string;
  status: AuctionStatus;
  category: string;
  primary_image_url: string | null;
  starting_price: number;
  currency: string;
  start_time: string;
  end_time: string;
  bid_id: string;
  revision: number;
  commitment: string;
  first_submitted_at: string;
  submitted_at: string;
  withdrawn: boolean;
  withdrawn_at: string | null;
  revisions_remaining: number;
  is_closed: boolean;
  result: MyBidOutcome | null;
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
  outcome: AuctionOutcome;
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
      void qc.invalidateQueries({ queryKey: ["bids", "list"] });
      void qc.invalidateQueries({ queryKey: ["bids", "history", auctionId] });
      void qc.invalidateQueries({ queryKey: ["auctions"] }); // bid count
    },
  });
}

/** Withdraw your current sealed revision (live auctions only; enforced again by the database). */
export function useWithdrawBid(auctionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => authedApi<WithdrawalReceipt>(`/auctions/${enc(auctionId)}/bid/withdraw`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["bids"] });
      void qc.invalidateQueries({ queryKey: ["auctions"] }); // public bid count excludes withdrawn bids
    },
  });
}

export const MY_BIDS_PAGE_SIZE = 100; // backend maximum: one page covers almost every bidder, so stats and tabs are exact

export function useMyBids(page: number) {
  return useQuery({
    queryKey: ["bids", "list", page],
    queryFn: () =>
      authedApi<Page<MyBidSummary>>(`/me/bids?limit=${MY_BIDS_PAGE_SIZE}&offset=${(page - 1) * MY_BIDS_PAGE_SIZE}`),
  });
}

export function useMyBidHistory(auctionId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["bids", "history", auctionId],
    queryFn: () => authedApi<MyBidHistory>(`/me/bids/${enc(auctionId)}/events`),
    enabled,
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
