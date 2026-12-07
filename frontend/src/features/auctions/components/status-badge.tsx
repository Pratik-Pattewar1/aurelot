import type { AuctionStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

/* Figma status chips: small square tags; colour is never the only signal (the label is always shown). */
const STYLES: Record<AuctionStatus, { label: string; className: string }> = {
  live: { label: "Live", className: "bg-[#dce7df] text-[#1f4a36]" },
  scheduled: { label: "Upcoming", className: "bg-stone text-carbon" },
  closing: { label: "Closing", className: "bg-oxblood/10 text-oxblood" },
  closed: { label: "Closed", className: "bg-plinth text-carbon" },
  draft: { label: "Draft", className: "bg-paper text-muted-foreground ring-1 ring-inset ring-plinth" },
  cancelled: { label: "Cancelled", className: "bg-plinth text-muted-foreground line-through" },
};

export function StatusBadge({ status, className }: { status: AuctionStatus; className?: string }) {
  const style = STYLES[status];
  return (
    <span className={cn("inline-flex items-center rounded-sm px-2 py-1 text-[11px] font-medium leading-none", style.className, className)}>
      {style.label}
    </span>
  );
}
