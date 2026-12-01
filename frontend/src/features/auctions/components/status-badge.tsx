import type { AuctionStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const STYLES: Record<AuctionStatus, { label: string; className: string; pulse?: boolean }> = {
  live: { label: "Live", className: "bg-success/12 text-success ring-success/25", pulse: true },
  scheduled: { label: "Upcoming", className: "bg-brass/15 text-brass-foreground ring-brass/30 dark:text-brass" },
  closing: { label: "Closing", className: "bg-destructive/10 text-destructive ring-destructive/25" },
  closed: { label: "Closed", className: "bg-muted text-muted-foreground ring-border" },
  draft: { label: "Draft", className: "bg-muted text-muted-foreground ring-border border-dashed" },
  cancelled: { label: "Cancelled", className: "bg-muted text-muted-foreground ring-border line-through" },
};

export function StatusBadge({ status, className }: { status: AuctionStatus; className?: string }) {
  const style = STYLES[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset",
        style.className,
        className,
      )}
    >
      {style.pulse && (
        <span aria-hidden className="relative flex size-1.5">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60 motion-reduce:hidden" />
          <span className="relative inline-flex size-1.5 rounded-full bg-current" />
        </span>
      )}
      {style.label}
    </span>
  );
}
