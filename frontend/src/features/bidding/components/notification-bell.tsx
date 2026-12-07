"use client";

import { Bell } from "lucide-react";
import { useRouter } from "next/navigation";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { type AppNotification, useMarkNotificationRead, useNotifications } from "../api";

export function describeNotification(n: AppNotification): string {
  const title = String(n.payload.title ?? "an auction");
  switch (n.type) {
    case "auction.won":
      return `You won "${title}" for ${formatMoney(Number(n.payload.amount), String(n.payload.currency ?? "INR"))}`;
    case "auction.published":
      return `New auction: "${title}"`;
    case "auction.cancelled":
      return `"${title}" was cancelled. Your sealed bid was never opened`;
    case "auction.ended_withdrawn":
      // Neutral by design: the withdrawn bid was never opened, so no won/lost wording.
      return `"${title}" has closed. Your bid was withdrawn before closing and was not considered`;
    case "auction.ended":
      return n.payload.outcome === "reserve_not_met"
        ? `"${title}" closed without a sale (reserve not met)`
        : `"${title}" has closed. See the results`;
    case "ai.quota_threshold": {
      const provider = n.payload.provider === "groq" ? "GroqCloud" : "Gemini";
      return Number(n.payload.threshold) >= 100
        ? `${provider} has reached its daily request limit (${n.payload.used}/${n.payload.limit}); AI uses fallbacks until it resets`
        : `${provider} has used ${n.payload.threshold}% of its daily request limit (${n.payload.used}/${n.payload.limit})`;
    }
    default:
      return `Update on "${title}"`;
  }
}

export function NotificationBell() {
  const router = useRouter();
  const { data } = useNotifications();
  const markRead = useMarkNotificationRead();
  const items = data ?? [];
  const unread = items.filter((n) => !n.read_at).length;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative grid size-8 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-stone hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Bell className="size-4" aria-hidden />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-sm bg-oxblood px-1 text-[10px] font-semibold text-oxblood">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        {/* Base UI: a group label must live inside a group (else runtime error #31). */}
        <DropdownMenuGroup>
        <DropdownMenuLabel>Notifications</DropdownMenuLabel>
        {items.length === 0 ? (
          <p className="px-2 py-4 text-center text-sm text-muted-foreground">Nothing yet.</p>
        ) : (
          items.slice(0, 8).map((n) => (
            <DropdownMenuItem
              key={n.id}
              className="items-start gap-2 py-2"
              onClick={() => {
                if (!n.read_at) markRead.mutate(n.id);
                if (n.payload.auction_id) router.push(`/auctions/${String(n.payload.auction_id)}`);
              }}
            >
              <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-oxblood")} aria-hidden />
              <span className="grid gap-0.5">
                <span className={cn("text-sm leading-snug", !n.read_at && "font-medium")}>{describeNotification(n)}</span>
                <span className="text-xs text-muted-foreground">{formatDateTime(n.created_at)}</span>
              </span>
            </DropdownMenuItem>
          ))
        )}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
