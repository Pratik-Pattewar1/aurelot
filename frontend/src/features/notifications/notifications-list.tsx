"use client";

import { ArrowRight, CheckCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageBody } from "@/components/layout/page-intro";
import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import {
  type AppNotification, NOTIFICATIONS_PAGE_SIZE, useMarkAllNotificationsRead, useMarkNotificationRead, useNotificationPage,
} from "@/features/bidding/api";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { describeNotification, notificationHref } from "./notification-text";

const FILTERS = [
  { label: "All", unreadOnly: false },
  { label: "Unread", unreadOnly: true },
] as const;

/** Figma-consistent list: Stone page, white folio rows, Oxblood unread markers, mono timestamps. */
export function NotificationsList() {
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const { data, error, isPending, isFetching, refetch } = useNotificationPage(page, unreadOnly);
  const markAll = useMarkAllNotificationsRead();
  const pages = data ? Math.max(1, Math.ceil(data.total / NOTIFICATIONS_PAGE_SIZE)) : 1;
  const current = Math.min(page, pages);

  return (
    <PageBody>
      <div className="grid min-w-0 grid-cols-1 gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="Filter notifications" className="flex flex-wrap gap-2">
            {FILTERS.map((f) => (
              <button key={f.label} type="button" aria-pressed={unreadOnly === f.unreadOnly}
                      onClick={() => { setUnreadOnly(f.unreadOnly); setPage(1); }}
                      className={cn("h-12 rounded-sm border px-4 text-[15px] transition-colors focus-visible:outline-2 focus-visible:outline-oxblood",
                        unreadOnly === f.unreadOnly ? "border-carbon bg-carbon text-white" : "border-plinth bg-paper hover:bg-plinth/50")}>
                {f.label}{f.unreadOnly && data ? ` (${data.unread})` : ""}
              </button>
            ))}
          </div>
          <button type="button" onClick={() => markAll.mutate()} disabled={!data || data.unread === 0 || markAll.isPending}
                  className="inline-flex h-12 items-center gap-2 rounded-sm border border-plinth bg-paper px-4 text-[15px] font-medium text-oxblood transition-colors hover:bg-plinth/50 focus-visible:outline-2 focus-visible:outline-oxblood disabled:pointer-events-none disabled:opacity-50">
            <CheckCheck className="size-4" aria-hidden /> {markAll.isPending ? "Marking…" : "Mark all as read"}
          </button>
        </div>
        {markAll.isError && <p role="alert" className="text-sm text-destructive">Could not mark your notifications as read. Please try again.</p>}

        {isPending ? (
          <div className="grid gap-2" aria-busy="true">
            {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20 rounded-sm" />)}
          </div>
        ) : error ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : data.items.length === 0 && page > 1 ? (
          <div className="grid justify-items-start gap-3 rounded-sm border border-plinth bg-paper p-6">
            <p className="font-medium">This page no longer has any notifications.</p>
            <button type="button" onClick={() => setPage(1)} className="text-[15px] font-medium text-oxblood hover:underline">Go to the first page</button>
          </div>
        ) : data.items.length === 0 ? (
          <EmptyState
            title={unreadOnly ? "You're all caught up" : "No notifications yet"}
            description={unreadOnly ? "There are no unread notifications." : "Auction updates and results will appear here."}
          />
        ) : (
          <div className={cn("grid gap-4 transition-opacity", isFetching && "opacity-70")}>
            <p className="text-sm text-muted-foreground" aria-live="polite">
              Showing {(current - 1) * NOTIFICATIONS_PAGE_SIZE + 1}–{(current - 1) * NOTIFICATIONS_PAGE_SIZE + data.items.length} of {data.total}
              {unreadOnly ? " unread" : ""} notifications · {data.unread} unread
            </p>
            <ul className="grid gap-2">
              {data.items.map((n) => <NotificationRow key={n.id} n={n} />)}
            </ul>
            <Pagination page={current} pages={pages} label="Notification pages"
                        onChange={(p) => { setPage(p); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
          </div>
        )}
      </div>
    </PageBody>
  );
}

function NotificationRow({ n }: { n: AppNotification }) {
  const router = useRouter();
  const markRead = useMarkNotificationRead();
  const href = notificationHref(n);
  const unread = !n.read_at;
  const body = (
    <>
      <span className={cn("mt-2 size-2 shrink-0 rounded-full", unread ? "bg-oxblood" : "bg-transparent")} aria-hidden />
      <span className="grid min-w-0 flex-1 gap-1">
        <span className={cn("text-[15px] leading-snug wrap-anywhere", unread && "font-medium")}>
          {unread && <span className="sr-only">Unread: </span>}
          {describeNotification(n)}
        </span>
        <span className="font-mono text-xs text-muted-foreground">{formatDateTime(n.created_at)}</span>
      </span>
    </>
  );
  const row = "flex min-w-0 items-start gap-3 rounded-sm border border-plinth bg-paper p-4 sm:p-5";
  return (
    <li className="grid gap-2">
      {href ? (
        <Link href={href} className={cn(row, "transition-colors hover:bg-plinth/30 focus-visible:outline-2 focus-visible:outline-oxblood")}
              onClick={(e) => {
                if (!unread) return;
                e.preventDefault(); // mark read first, then navigate, so the list is correct on return
                markRead.mutate(n.id, { onSettled: () => router.push(href) });
              }}>
          {body}
          <ArrowRight className="mt-1 size-4 shrink-0 text-oxblood" aria-hidden />
        </Link>
      ) : (
        <div className={row}>
          {body}
          {unread && (
            <button type="button" onClick={() => markRead.mutate(n.id)} disabled={markRead.isPending}
                    className="shrink-0 text-sm font-medium text-oxblood hover:underline">
              Mark as read
            </button>
          )}
        </div>
      )}
    </li>
  );
}
