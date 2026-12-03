import { Clock, ImageOff, Lock, Users } from "lucide-react";
import Link from "next/link";

import { ImageCarousel } from "@/components/image-carousel";
import type { AuctionPublic } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";

import { Countdown } from "./countdown";
import { StatusBadge } from "./status-badge";

export function AuctionCard({ auction, priority = false }: { auction: AuctionPublic; priority?: boolean }) {
  const images = (auction.image_urls?.length ? auction.image_urls : auction.primary_image_url ? [auction.primary_image_url] : [])
    .map((url, i) => ({ url, alt: i === 0 ? auction.title : `${auction.title}, photo ${i + 1}` }));
  const href = `/auctions/${auction.id}`;
  return (
    // Stretched-link card: the title link covers the card; carousel controls sit above it (z-20),
    // so arrows and dots never navigate and no interactive element is nested inside a link.
    <article
      className="group relative flex flex-col overflow-hidden rounded-2xl bg-card ring-1 ring-foreground/10 transition-all hover:-translate-y-0.5 hover:shadow-lg hover:ring-brass/50 focus-within:ring-2 focus-within:ring-ring motion-reduce:transition-none motion-reduce:hover:translate-y-0"
    >
      <div className="relative aspect-[4/3] overflow-hidden bg-muted">
        <ImageCarousel
          images={images}
          label={auction.title}
          priority={priority}
          href={href}
          // Card widths: 4 columns ≈ 270px (xl), 3 ≈ 340px (lg), 2 = 50vw (sm), full width on phones.
          sizes="(min-width: 1280px) 270px, (min-width: 1024px) 340px, (min-width: 640px) 50vw, 100vw"
          className="absolute inset-0"
          imageClassName="transition-[transform,opacity] duration-500 group-hover:scale-[1.03] motion-reduce:transition-none"
          fallback={
            // No photo supplied for this listing (not a loading state).
            <div className="grid size-full place-items-center text-muted-foreground" role="img" aria-label="No photo for this listing">
              <span className="grid justify-items-center gap-1 text-xs">
                <ImageOff className="size-6" aria-hidden />
                No photo · {auction.category}
              </span>
            </div>
          }
        />
        <StatusBadge status={auction.status} className="pointer-events-none absolute left-4 top-4 z-10 bg-background/90 backdrop-blur" />
      </div>

      <div className="flex flex-1 flex-col gap-3 p-5">
        <h3 className="line-clamp-2 text-base font-semibold leading-snug">
          <Link href={href} className="focus-visible:outline-none after:absolute after:inset-0 after:z-0 after:content-['']">
            {auction.title}
          </Link>
        </h3>
        {auction.item_condition && (
          <p className="text-xs text-muted-foreground">{auction.item_condition}</p>
        )}

        <div className="mt-auto flex items-end justify-between gap-3 pt-2">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-muted-foreground">Starting at</p>
            <p className="font-heading text-2xl leading-tight">
              {formatMoney(auction.starting_price, auction.currency)}
            </p>
          </div>
          <div className="flex flex-col items-end gap-1 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3.5" aria-hidden />
              <Countdown status={auction.status} startTime={auction.start_time} endTime={auction.end_time} />
            </span>
            {auction.bid_count !== null && (
              <span className="inline-flex items-center gap-1">
                <Users className="size-3.5" aria-hidden />
                {auction.bid_count} sealed {auction.bid_count === 1 ? "bid" : "bids"}
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5 border-t px-5 py-2.5 text-[11px] text-muted-foreground">
        <Lock className="size-3" aria-hidden />
        Bids stay sealed until close
      </div>
    </article>
  );
}
