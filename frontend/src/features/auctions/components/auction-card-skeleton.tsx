import { cn } from "@/lib/utils";

/** One shimmering bar or block (shared `.image-skeleton` shimmer; static under reduced motion). */
export function Shimmer({ className }: { className?: string }) {
  return <div aria-hidden className={cn("image-skeleton rounded-sm", className)} />;
}

/**
 * Placeholder with the exact frame of `AuctionCard` (16:10 photo, title, price and timing row),
 * shown while auction DATA is loading, so results replace it without a layout jump.
 */
export function AuctionCardSkeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden data-testid="auction-card-skeleton"
         className={cn("flex flex-col overflow-hidden rounded-sm border border-plinth bg-paper", className)}>
      <Shimmer className="aspect-[16/10] rounded-none" />
      <div className="flex flex-1 flex-col px-4 pb-3 pt-4">
        <div className="grid gap-2">
          <Shimmer className="h-4 w-11/12" />
          <Shimmer className="h-4 w-3/5" />
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-plinth pt-3">
          <div className="grid gap-1.5"><Shimmer className="h-3 w-16" /><Shimmer className="h-5 w-24" /></div>
          <div className="grid gap-1.5"><Shimmer className="h-3 w-14" /><Shimmer className="h-5 w-20" /></div>
        </div>
        <Shimmer className="mt-3 h-3 w-1/2" />
      </div>
    </div>
  );
}

/**
 * Four card placeholders in the auction grid: 4 per row on desktop (xl), 3 on laptops (lg),
 * 2 on tablets and phones, i.e. one row of the real grid at every breakpoint.
 */
export function AuctionGridSkeleton({ grid, label = "Loading auctions" }: { grid: string; label?: string }) {
  return (
    <div className={grid} role="status" aria-busy="true" aria-label={label}>
      {Array.from({ length: 4 }).map((_, i) => (
        <AuctionCardSkeleton key={i} className={cn(i === 2 && "hidden lg:flex", i === 3 && "hidden xl:flex")} />
      ))}
      <span className="sr-only">{label}…</span>
    </div>
  );
}
