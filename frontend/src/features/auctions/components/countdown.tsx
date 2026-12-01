"use client";

import { useSyncExternalStore } from "react";

import type { AuctionStatus } from "@/lib/api/types";
import { formatRemaining } from "@/lib/format";

// One shared 1-second clock for every countdown on the page.
function subscribe(onTick: () => void) {
  const id = window.setInterval(onTick, 1000);
  return () => window.clearInterval(id);
}
const getNowSeconds = () => Math.floor(Date.now() / 1000);
const getServerNow = () => null; // no clock during SSR: avoids hydration mismatch

/**
 * Display-only countdown. The SERVER clock decides when bidding closes;
 * this component never gates any action.
 */
export function Countdown({
  status,
  startTime,
  endTime,
}: {
  status: AuctionStatus;
  startTime: string;
  endTime: string;
}) {
  const nowSeconds = useSyncExternalStore(subscribe, getNowSeconds, getServerNow);

  if (nowSeconds === null) return <span className="tabular-nums text-muted-foreground">—</span>;
  const now = nowSeconds * 1000;

  const start = Date.parse(startTime);
  const end = Date.parse(endTime);

  let label: string;
  if (status === "closed" || status === "cancelled") label = "Ended";
  else if (status === "closing" || now >= end) label = "Closing…";
  else if (status === "scheduled" || now < start) label = `Opens in ${formatRemaining(start - now)}`;
  else label = `${formatRemaining(end - now)} left`;

  return (
    <span className="tabular-nums" aria-live="off">
      {label}
    </span>
  );
}
