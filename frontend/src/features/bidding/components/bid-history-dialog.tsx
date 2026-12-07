"use client";

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format";

import { useMyBidHistory } from "../api";

const EVENT_LABEL = { submitted: "Submitted", revised: "Revised", withdrawn: "Withdrawn", resubmitted: "New bid after withdrawal" } as const;

/** "Your revision history" (Figma 06): your own events, commitments and times only, never amounts. */
export function BidHistoryDialog({ auctionId, title, open, onOpenChange }: {
  auctionId: string; title?: string; open: boolean; onOpenChange: (open: boolean) => void;
}) {
  const history = useMyBidHistory(auctionId, open);
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Your revision history</AlertDialogTitle>
          <AlertDialogDescription>
            {title ? `${title}. ` : ""}Commitments and times only; amounts are never kept in your history.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {history.isPending ? (
          <Skeleton className="h-24 rounded-sm" />
        ) : history.error ? (
          <p className="text-sm text-destructive">Could not load your history.</p>
        ) : (
          <ol className="grid max-h-72 gap-2 overflow-y-auto text-sm">
            {history.data.events.map((e, i) => (
              <li key={`${e.revision}-${e.event}-${i}`} className="grid gap-0.5 rounded-sm bg-stone px-3 py-2">
                <span className="flex justify-between gap-2 font-medium">
                  <span>{EVENT_LABEL[e.event]} · revision {e.revision}</span>
                  <span className="text-xs font-normal text-muted-foreground tabular-nums">{formatDateTime(e.occurred_at)}</span>
                </span>
                <code className="font-mono text-[11px] text-muted-foreground" title={e.commitment}>{e.commitment.slice(0, 24)}…</code>
              </li>
            ))}
          </ol>
        )}
        <AlertDialogFooter><AlertDialogCancel>Close</AlertDialogCancel></AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
