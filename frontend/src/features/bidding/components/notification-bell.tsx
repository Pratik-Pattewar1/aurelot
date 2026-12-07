"use client";

import { Bell, CheckCheck } from "lucide-react";
import { useRouter } from "next/navigation";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { describeNotification, notificationHref } from "@/features/notifications/notification-text";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useMarkAllNotificationsRead, useMarkNotificationRead, useNotifications } from "../api";

/** Kept for existing importers; the wording lives in features/notifications/notification-text. */
export { describeNotification } from "@/features/notifications/notification-text";

const BELL_ITEMS = 8;

export function NotificationBell() {
  const router = useRouter();
  const { data } = useNotifications();
  const markRead = useMarkNotificationRead();
  const markAll = useMarkAllNotificationsRead();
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
          <span data-testid="unread-badge"
                className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-sm bg-oxblood px-1 text-[10px] font-semibold leading-none text-white tabular-nums">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        {/* Base UI: a group label must live inside a group (else runtime error #31). */}
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex items-center justify-between gap-2">
            <span>Notifications</span>
            {unread > 0 && <span className="font-normal text-muted-foreground">{unread} unread</span>}
          </DropdownMenuLabel>
          {items.length === 0 ? (
            <p className="px-2 py-4 text-center text-sm text-muted-foreground">Nothing yet.</p>
          ) : (
            items.slice(0, BELL_ITEMS).map((n) => {
              const href = notificationHref(n);
              return (
                <DropdownMenuItem
                  key={n.id}
                  className="items-start gap-2 py-2"
                  onClick={() => {
                    if (!n.read_at) markRead.mutate(n.id);
                    if (href) router.push(href);
                  }}
                >
                  <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-oxblood")} aria-hidden />
                  <span className="grid gap-0.5">
                    <span className={cn("text-sm leading-snug", !n.read_at && "font-medium")}>
                      {!n.read_at && <span className="sr-only">Unread: </span>}
                      {describeNotification(n)}
                    </span>
                    <span className="text-xs text-muted-foreground">{formatDateTime(n.created_at)}</span>
                  </span>
                </DropdownMenuItem>
              );
            })
          )}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          {unread > 0 && (
            <DropdownMenuItem disabled={markAll.isPending} onClick={() => markAll.mutate()} className="gap-2 text-oxblood">
              <CheckCheck className="size-4" aria-hidden /> Mark all as read
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onClick={() => router.push("/notifications")} className="font-medium">
            View all notifications
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
