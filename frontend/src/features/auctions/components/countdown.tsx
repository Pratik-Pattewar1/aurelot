"use client";

import type { AuctionStatus } from "@/lib/api/types";
import { formatRemaining } from "@/lib/format";
import { useNow } from "@/lib/use-now";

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
  const now = useNow();
  if (now === null) return <span className="tabular-nums text-muted-foreground">—</span>;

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
