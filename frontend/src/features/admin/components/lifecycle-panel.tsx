"use client";

import { Check, CircleSlash, Gavel, Rocket, Trash2, Undo2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import { ApiError } from "@/lib/api/client";
import type { AuctionAdminDetail, AuctionStatus } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useNow } from "@/lib/use-now";
import { cn } from "@/lib/utils";

import { useLifecycleAction } from "../api";

const STAGES: { status: AuctionStatus; label: string }[] = [
  { status: "draft", label: "Draft" },
  { status: "scheduled", label: "Scheduled" },
  { status: "live", label: "Live" },
  { status: "closed", label: "Closed" },
];
const ORDER: Record<AuctionStatus, number> = { draft: 0, scheduled: 1, live: 2, closing: 2.5, closed: 3, cancelled: -1 };

type Dialog = "publish" | "unpublish" | "cancel" | "close" | "delete" | null;

export function LifecyclePanel({ auction }: { auction: AuctionAdminDetail }) {
  const router = useRouter();
  const mutation = useLifecycleAction(auction.id);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [reason, setReason] = useState("");
  const [problems, setProblems] = useState<string[]>([]);

  const now = useNow();
  const goesLiveNow = now !== null && new Date(auction.start_time).getTime() <= now;
  const s = auction.status;

  async function run(action: Exclude<Dialog, null>) {
    setProblems([]);
    try {
      let detail: AuctionAdminDetail | null = null;
      if (action === "cancel") detail = await mutation.mutateAsync({ action, version: auction.version, reason: reason.trim() });
      else if (action === "close") detail = await mutation.mutateAsync({ action, version: auction.version, confirm: true });
      else detail = await mutation.mutateAsync({ action, version: auction.version });
      setDialog(null);
      setReason("");
      const messages = {
        publish: goesLiveNow ? "Auction is live" : "Auction scheduled",
        unpublish: "Moved back to draft",
        cancel: "Auction cancelled",
        close: detail?.status === "closed" ? "Auction closed and results verified" : "Bidding stopped; results are being finalised",
        delete: "Draft deleted",
      };
      toast.success(messages[action]);
      if (action === "delete") router.replace("/admin");
    } catch (error) {
      setDialog(null);
      if (error instanceof ApiError && error.problems.length) setProblems(error.problems);
      else toast.error(error instanceof ApiError ? error.message : "Something went wrong");
    }
  }

  return (
    <section className="grid gap-5 rounded-sm bg-paper p-6 border border-plinth" aria-labelledby="lifecycle-title">
      <div className="flex items-center justify-between gap-3">
        <h2 id="lifecycle-title" className="text-2xl font-medium">Lifecycle</h2>
        <StatusBadge status={s} />
      </div>

      {s === "cancelled" ? (
        <Alert>
          <CircleSlash aria-hidden />
          <AlertTitle>Cancelled</AlertTitle>
          <AlertDescription>{auction.cancel_reason ?? "No reason recorded."}</AlertDescription>
        </Alert>
      ) : (
        <ol className="grid grid-cols-4 gap-2" aria-label="Auction stages">
          {STAGES.map((stage) => {
            const reached = ORDER[s] >= ORDER[stage.status];
            const current = s === stage.status || (s === "closing" && stage.status === "closed");
            return (
              <li key={stage.status} className="grid justify-items-center gap-1.5 text-center" aria-current={current ? "step" : undefined}>
                <span className={cn(
                  "grid size-7 place-items-center rounded-sm border text-xs",
                  reached ? "border-transparent bg-primary text-primary-foreground" : "text-muted-foreground",
                  current && "ring-2 ring-oxblood ring-offset-2 ring-offset-card",
                )}>
                  {reached && !current ? <Check className="size-3.5" aria-hidden /> : ORDER[stage.status] + 1}
                </span>
                <span className={cn("text-xs", current ? "font-medium" : "text-muted-foreground")}>
                  {s === "closing" && stage.status === "closed" ? "Closing…" : stage.label}
                </span>
              </li>
            );
          })}
        </ol>
      )}

      <dl className="grid gap-1.5 text-sm">
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">Opens</dt><dd>{formatDateTime(auction.start_time)}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">Closes</dt><dd>{formatDateTime(auction.end_time)}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">Sealed bids</dt><dd className="tabular-nums">{auction.bid_count}</dd></div>
      </dl>

      {problems.length > 0 && (
        <Alert variant="destructive" role="alert">
          <AlertTitle>Not ready to publish</AlertTitle>
          <AlertDescription>
            <ul className="list-disc pl-4">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-2">
        {s === "draft" && (
          <Button size="lg" className="h-12 justify-start rounded-sm px-5" onClick={() => setDialog("publish")} disabled={mutation.isPending}>
            <Rocket aria-hidden /> {goesLiveNow ? "Publish & go live now" : "Publish & schedule"}
          </Button>
        )}
        {s === "scheduled" && (
          <Button variant="outline" onClick={() => setDialog("unpublish")} disabled={mutation.isPending}>
            <Undo2 aria-hidden /> Move back to draft
          </Button>
        )}
        {s === "live" && (
          <Button onClick={() => setDialog("close")} disabled={mutation.isPending}>
            <Gavel aria-hidden /> Close auction now
          </Button>
        )}
        {(s === "draft" || s === "scheduled" || s === "live") && (
          <Button variant="destructive" onClick={() => setDialog("cancel")} disabled={mutation.isPending}>
            <CircleSlash aria-hidden /> Cancel auction
          </Button>
        )}
        {s === "draft" && (
          <Button variant="ghost" className="text-destructive" onClick={() => setDialog("delete")} disabled={mutation.isPending}>
            <Trash2 aria-hidden /> Delete draft
          </Button>
        )}
        {s === "live" && (
          <p className="text-xs text-muted-foreground">
            Title, prices and times are locked while bidding is open. The auction closes automatically at the end time.
            Close now ends it early and reveals the winner; Cancel withdraws it with no winner.
          </p>
        )}
        {s === "closing" && (
          <p className="text-xs text-muted-foreground">Bidding has ended. Results will be finalised by the sealed-bid engine.</p>
        )}
      </div>

      <AlertDialog open={dialog !== null} onOpenChange={(open) => !open && setDialog(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {dialog === "publish" && (goesLiveNow ? "Publish and open bidding now?" : "Publish and schedule?")}
              {dialog === "unpublish" && "Move back to draft?"}
              {dialog === "cancel" && "Cancel this auction?"}
              {dialog === "close" && "Close this auction now?"}
              {dialog === "delete" && "Delete this draft permanently?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {dialog === "publish" &&
                (goesLiveNow
                  ? "Bidders can submit sealed bids immediately. Title, prices and times lock once bidding opens."
                  : `Bidders will see this auction now; bidding opens on ${formatDateTime(auction.start_time)}.`)}
              {dialog === "unpublish" && "The auction disappears from the marketplace until you publish it again."}
              {dialog === "cancel" &&
                (s === "live"
                  ? `Bidding stops immediately${auction.bid_count ? ` and ${auction.bid_count} sealed bid(s) will be voided` : ""}. This cannot be undone.`
                  : "The auction will be withdrawn. This cannot be undone.")}
              {dialog === "close" &&
                `Bidding stops immediately, before the scheduled end (${formatDateTime(auction.end_time)}). ` +
                `${auction.bid_count ? `All ${auction.bid_count} sealed bid(s) are then verified and revealed, the reserve price is applied and the highest valid bidder wins.` : "No bids were placed, so it closes without a winner."} ` +
                "This is recorded in the audit log and cannot be undone."}
              {dialog === "delete" && "The draft and its images are removed. The audit log keeps a record."}
            </AlertDialogDescription>
          </AlertDialogHeader>

          {dialog === "cancel" && (
            <div className="grid gap-2">
              <Label htmlFor="cancel-reason">Reason (recorded in the audit log)</Label>
              <Textarea id="cancel-reason" value={reason} maxLength={500} rows={3}
                        onChange={(e) => setReason(e.target.value)} placeholder="e.g. Item withdrawn by the donor" />
            </div>
          )}

          <AlertDialogFooter>
            <AlertDialogCancel disabled={mutation.isPending}>Keep as is</AlertDialogCancel>
            <Button
              variant={dialog === "cancel" || dialog === "delete" ? "destructive" : "default"}
              disabled={mutation.isPending || (dialog === "cancel" && reason.trim().length < 5)}
              onClick={() => dialog && run(dialog)}
            >
              {mutation.isPending ? "Working…" : "Confirm"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
