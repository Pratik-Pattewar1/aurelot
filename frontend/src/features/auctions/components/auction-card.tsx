"use client";

import { ArrowUpRight, ImageOff } from "lucide-react";
import Link from "next/link";

import { ImageCarousel } from "@/components/image-carousel";
import type { AuctionPublic } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useCardTiming } from "./card-timing";
import { StatusBadge } from "./status-badge";

/** Figma "Marketplace / Auction card". Works signed in and signed out (detail pages are public). */
export function AuctionCard({ auction, priority = false }: { auction: AuctionPublic; priority?: boolean }) {
  const images = (auction.image_urls?.length ? auction.image_urls : auction.primary_image_url ? [auction.primary_image_url] : [])
    .map((url, i) => ({ url, alt: i === 0 ? auction.title : `${auction.title}, photo ${i + 1}` }));
  const href = `/auctions/${auction.id}`;
  const timing = useCardTiming(auction.status, auction.start_time, auction.end_time);
  const Note = timing.note.icon;
  return (
    // Stretched-link card: the title link covers the card; carousel controls sit above it (z-20),
    // so arrows and dots never navigate and no interactive element is nested inside a link.
    <article className="group relative flex flex-col overflow-hidden rounded-sm border border-plinth bg-paper transition-shadow hover:shadow-[0_8px_24px_-12px_rgb(22_22_26/0.35)] focus-within:outline-2 focus-within:outline-oxblood">
      <div className="relative aspect-[16/10] overflow-hidden bg-stone">
        <ImageCarousel
          images={images}
          label={auction.title}
          priority={priority}
          href={href}
          sizes="(min-width: 1280px) 300px, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw"
          className="absolute inset-0"
          imageClassName="transition-[transform,opacity] duration-500 group-hover:scale-[1.03] motion-reduce:transition-none"
          fallback={
            <div className="grid size-full place-items-center text-muted-foreground" role="img" aria-label="Photo unavailable">
              <span className="grid justify-items-center gap-1 text-xs">
                <ImageOff className="size-6" aria-hidden />
                Photo unavailable
              </span>
            </div>
          }
        />
        <StatusBadge status={auction.status} className="pointer-events-none absolute left-3 top-3 z-10" />
      </div>

      <div className="flex flex-1 flex-col px-4 pb-3 pt-4">
        <div className="flex items-start justify-between gap-3">
          <h3 className="line-clamp-2 text-[17px] font-medium leading-snug">
            <Link href={href} className="focus-visible:outline-none after:absolute after:inset-0 after:z-0 after:content-['']">
              {auction.title}
            </Link>
          </h3>
          <ArrowUpRight className="mt-0.5 size-4 shrink-0 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" aria-hidden />
        </div>

        <dl className="mt-auto grid grid-cols-2 gap-3 border-t border-plinth pt-3 text-xs [margin-top:max(1rem,auto)]">
          <div className="grid gap-0.5">
            <dt className="text-muted-foreground">Starting price</dt>
            <dd className="text-[17px] font-medium tabular-nums">{formatMoney(auction.starting_price, auction.currency)}</dd>
          </div>
          <div className="grid gap-0.5">
            <dt className="text-muted-foreground">{timing.label}</dt>
            <dd className={cn("pt-0.5 text-[13px] font-medium tabular-nums", timing.live && "text-live")}>{timing.value}</dd>
          </div>
        </dl>
        <p className="mt-3 flex items-center gap-1.5 text-[11px] text-muted-foreground">
          <Note className="size-3" aria-hidden /> {timing.note.text}
          {auction.bid_count !== null && auction.status === "live" && (
            <span className="ml-auto">{auction.bid_count} sealed {auction.bid_count === 1 ? "bid" : "bids"}</span>
          )}
        </p>
      </div>
    </article>
  );
}
