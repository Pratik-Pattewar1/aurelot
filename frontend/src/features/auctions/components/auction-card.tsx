import { Clock, Lock, Users } from "lucide-react";
import Image from "next/image";
import Link from "next/link";

import type { AuctionPublic } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";

import { Countdown } from "./countdown";
import { StatusBadge } from "./status-badge";

export function AuctionCard({ auction }: { auction: AuctionPublic }) {
  return (
    <Link
      href={`/auctions/${auction.id}`}
      className="group relative flex flex-col overflow-hidden rounded-2xl bg-card ring-1 ring-foreground/10 transition-all hover:-translate-y-0.5 hover:shadow-lg hover:ring-brass/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring motion-reduce:transition-none motion-reduce:hover:translate-y-0"
    >
      <div className="relative aspect-[4/3] overflow-hidden bg-gradient-to-br from-primary/90 to-primary">
        {auction.primary_image_url ? (
          <Image
            src={auction.primary_image_url}
            alt=""
            fill
            sizes="(min-width: 1024px) 360px, (min-width: 640px) 50vw, 100vw"
            className="object-cover transition-transform duration-500 group-hover:scale-[1.03] motion-reduce:transition-none"
          />
        ) : (
          <>
            <div
              aria-hidden
              className="absolute inset-0 opacity-[0.07] [background-image:repeating-linear-gradient(45deg,currentColor_0_1px,transparent_1px_12px)] text-primary-foreground"
            />
            <span className="absolute inset-x-5 bottom-4 font-heading text-3xl leading-none text-primary-foreground/90">
              {auction.category}
            </span>
          </>
        )}
        <StatusBadge status={auction.status} className="absolute left-4 top-4 bg-background/90 backdrop-blur" />
      </div>

      <div className="flex flex-1 flex-col gap-3 p-5">
        <h3 className="line-clamp-2 text-base font-semibold leading-snug">{auction.title}</h3>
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
    </Link>
  );
}
