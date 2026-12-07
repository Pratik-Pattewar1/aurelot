"use client";

import { Info, Lock } from "lucide-react";

import type { AuctionStatus } from "@/lib/api/types";
import { formatRemaining } from "@/lib/format";
import { useNow } from "@/lib/use-now";

const fmtDate = (iso: string, withTime: boolean) =>
  new Intl.DateTimeFormat("en-IN", withTime
    ? { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }
    : { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));

/**
 * Card timing column + footer note (Figma "Marketplace / Price and time").
 * Display only: the server clock decides when bidding opens and closes.
 */
export function useCardTiming(status: AuctionStatus, startTime: string, endTime: string) {
  const now = useNow();
  const start = Date.parse(startTime);
  const end = Date.parse(endTime);
  const ended = status === "closed" || status === "cancelled";
  if (ended || status === "closing" || (now !== null && now >= end)) {
    return {
      label: status === "cancelled" ? "Cancelled on" : ended ? "Closed on" : "Closing",
      value: ended ? fmtDate(endTime, false) : "Results pending",
      live: false,
      note: { icon: Info, text: "Bidding has ended" },
    };
  }
  if (status === "scheduled" || (now !== null && now < start)) {
    return { label: "Opens on", value: fmtDate(startTime, true), live: false, note: { icon: Info, text: "Bidding has not opened" } };
  }
  return {
    label: "Closes in",
    value: now === null ? "—" : formatRemaining(end - now),
    live: true,
    note: { icon: Lock, text: "Bids stay sealed until close" },
  };
}
