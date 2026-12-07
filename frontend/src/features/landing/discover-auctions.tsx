"use client";

import { ArrowRight, ArrowUpRight, ImageOff, Search } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { useCardTiming } from "@/features/auctions/components/card-timing";
import { StatusBadge } from "@/features/auctions/components/status-badge";
import { useAuctions } from "@/features/auctions/hooks/use-auctions";
import type { AuctionPublic } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
 * Figma 02 "Discover auctions". The approved composition is kept, but it shows REAL public
 * auctions (live soonest-closing first, then upcoming: the marketplace's own order), never
 * invented sample listings, prices or dates.
 */
const CHIPS = [
  { label: "All auctions", href: "/marketplace" },
  { label: "Electronics", href: "/marketplace?category=Electronics" },
  { label: "Collectibles", href: "/marketplace?category=Collectibles" },
  { label: "Furniture", href: "/marketplace?category=Furniture" },
];
const EXAMPLE = "Vintage cameras under ₹10,000 ending this week";

export function DiscoverAuctions() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const { data, isPending, error } = useAuctions(undefined, 1);
  const picks = (data?.items ?? []).filter((a) => a.status === "live" || a.status === "scheduled").slice(0, 4);

  return (
    <div className="grid min-w-0 grid-cols-1 gap-7">
      <form role="search" onSubmit={(e) => {
        e.preventDefault();
        const value = (q.trim() || EXAMPLE).slice(0, 300);
        router.push(`/marketplace?q=${encodeURIComponent(value)}`);
      }} className="flex min-h-[72px] items-center gap-3 rounded-sm border border-plinth bg-paper py-3 pl-5 pr-3 focus-within:outline-2 focus-within:outline-oxblood">
        <Search className="size-5 shrink-0" aria-hidden />
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={300} placeholder={EXAMPLE}
               aria-label="Search auctions" className="min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-carbon/80" />
        <button type="submit" className="h-12 shrink-0 rounded-sm bg-carbon px-6 text-[15px] font-medium text-white hover:bg-carbon/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-oxblood">
          Search
        </button>
      </form>

      <nav aria-label="Browse by category" className="flex flex-wrap gap-3">
        {CHIPS.map((c, i) => (
          <Link key={c.label} href={c.href}
                className={cn("rounded-sm border px-5 py-3 text-[15px] transition-colors focus-visible:outline-2 focus-visible:outline-oxblood",
                  i === 0 ? "border-carbon bg-carbon text-white" : "border-plinth bg-paper hover:bg-stone")}>
            {c.label}
          </Link>
        ))}
      </nav>

      <p className="text-[17px]">Closing soon &amp; upcoming</p>

      {isPending ? (
        <div className="grid gap-6 md:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))] md:items-end">
          <Skeleton className="aspect-square rounded-sm" />
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="hidden aspect-[232/412] rounded-sm md:block" />)}
        </div>
      ) : error || picks.length === 0 ? (
        <div className="grid justify-items-start gap-3 rounded-sm border border-plinth bg-paper p-8">
          <p className="text-lg font-medium">No live or upcoming auctions right now.</p>
          <p className="text-muted-foreground">Closed auctions and their published results stay in the marketplace.</p>
          <Link href="/marketplace" className="inline-flex items-center gap-2 font-medium text-oxblood hover:underline">
            Browse the marketplace <ArrowRight className="size-4" aria-hidden />
          </Link>
        </div>
      ) : (
        <ul className="grid gap-x-6 gap-y-10 sm:grid-cols-2 md:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))] md:items-end">
          {picks.map((a, i) => <li key={a.id} className={cn(i === 0 && "sm:col-span-2 md:col-span-1")}><CatalogueCard auction={a} featured={i === 0} /></li>)}
        </ul>
      )}
    </div>
  );
}

/** Figma "Curated catalogue" card: photo, title, starting price and timing. */
function CatalogueCard({ auction, featured }: { auction: AuctionPublic; featured: boolean }) {
  const timing = useCardTiming(auction.status, auction.start_time, auction.end_time);
  const photo = auction.primary_image_url ?? auction.image_urls?.[0] ?? null;
  return (
    <article className="group relative grid gap-4">
      <div className={cn("relative overflow-hidden rounded-sm bg-stone", featured ? "aspect-[4/3] md:aspect-square" : "aspect-[4/3] md:aspect-[232/300]")}>
        {photo ? (
          <Image src={photo} alt={auction.title} fill priority={featured}
                 sizes={featured ? "(min-width: 768px) 40vw, 100vw" : "(min-width: 768px) 20vw, 50vw"}
                 className="object-cover transition-transform duration-500 group-hover:scale-[1.03] motion-reduce:transition-none" />
        ) : (
          <span className="grid size-full place-items-center text-muted-foreground"><ImageOff className="size-6" aria-label="Photo unavailable" /></span>
        )}
        <StatusBadge status={auction.status} className="absolute left-3 top-3" />
      </div>
      <div className="grid gap-2">
        <h3 className={cn("font-medium leading-snug", featured ? "text-2xl" : "text-xl")}>
          <Link href={`/auctions/${auction.id}`} className="after:absolute after:inset-0 after:content-[''] focus-visible:outline-none">
            {auction.title}
          </Link>
        </h3>
        <div className="flex items-end justify-between gap-3 text-xs text-muted-foreground">
          <dl className="grid gap-1">
            <div className="flex gap-2"><dt>Starting price</dt><dd className="font-mono text-[13px] text-carbon">{formatMoney(auction.starting_price, auction.currency)}</dd></div>
            <div className="flex gap-1.5"><dt>{timing.label}</dt><dd className={cn(timing.live && "text-live")}>{timing.value}</dd></div>
          </dl>
          <ArrowUpRight className="size-5 shrink-0 text-oxblood transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" aria-hidden />
        </div>
      </div>
    </article>
  );
}
