"use client";

import { ArrowRight, ArrowUpRight, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ImageCarousel } from "@/components/image-carousel";
import { Shimmer } from "@/features/auctions/components/auction-card-skeleton";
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

/*
 * "Closing soon & upcoming" strip geometry (md and up). u is one fifth of the row's free width
 * (row width minus three 24px gaps). At rest all four cards are equal (1.25u wide each) with the
 * same photo height (1.293u). The card under the pointer grows to 2u wide with a 1.6u-tall photo
 * while the others narrow to 1u. Heights come from the row's width (container units), so width
 * (flex-grow) and height animate together; the row always reserves the expanded height, so the
 * page below never moves. Below md the four equal cards stack (2 per row on small tablets).
 */
const STRIP_VARS = { "--u": "calc((100cqw - 72px) / 5)" } as React.CSSProperties;
const STRIP = "grid gap-x-6 gap-y-10 sm:grid-cols-2 md:flex md:min-h-[calc(var(--u)*1.6_+_136px)] md:items-end md:gap-6";
const EASE = "duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none";
const WIDE = "(min-width: 48rem)"; // md: where the expanding strip is shown
const HOVER_INTENT_MS = 90;      // a pointer merely passing over a card does not expand it
const slotClass = (active: boolean) =>
  cn("min-w-0 transition-[flex-grow] md:basis-0", EASE, active ? "md:grow-2" : "md:grow");
const photoClass = (active: boolean) =>
  cn("relative aspect-[4/3] overflow-hidden rounded-sm transition-[height] md:aspect-auto", EASE,
     active ? "md:h-[calc(var(--u)*1.6)]" : "md:h-[calc(var(--u)*1.293)]");
const TEXT_BOX = "grid content-start gap-2 md:min-h-[120px]";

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
        <StripSkeleton />
      ) : error || picks.length === 0 ? (
        <div className="grid justify-items-start gap-3 rounded-sm border border-plinth bg-paper p-8">
          <p className="text-lg font-medium">No live or upcoming auctions right now.</p>
          <p className="text-muted-foreground">Closed auctions and their published results stay in the marketplace.</p>
          <Link href="/marketplace" className="inline-flex items-center gap-2 font-medium text-oxblood hover:underline">
            Browse the marketplace <ArrowRight className="size-4" aria-hidden />
          </Link>
        </div>
      ) : (
        <FeaturedStrip picks={picks} />
      )}
    </div>
  );
}

/**
 * The four "Closing soon & upcoming" cards. At rest all four are small and equal. One card at a
 * time is expanded:
 * - mouse: hovering a card expands it (after a short intent delay, so a pointer merely passing
 *   over a card does not expand it); moving to another card transfers the expansion; leaving
 *   the row returns all four to their small size;
 * - keyboard: focusing a card's link expands it; tabbing out of the row resets it;
 * - touch/pen (no hover) on the wide layout: the first tap expands a card, a second tap opens it,
 *   a tap elsewhere resets the row.
 * An expanding card only ever grows over the area it already covers, so the pointer cannot fall
 * onto a neighbour mid-transition (no flicker). Honours reduced motion.
 */
function FeaturedStrip({ picks }: { picks: AuctionPublic[] }) {
  const [active, setActive] = useState<number | null>(null);
  const row = useRef<HTMLUListElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const pointer = useRef("mouse");
  useEffect(() => () => window.clearTimeout(timer.current), []);

  // Touch: a tap outside the row returns the cards to their small size.
  useEffect(() => {
    if (active === null) return;
    const reset = (e: PointerEvent) => { if (!row.current?.contains(e.target as Node)) setActive(null); };
    document.addEventListener("pointerdown", reset);
    return () => document.removeEventListener("pointerdown", reset);
  }, [active]);

  function activate(i: number | null) {
    window.clearTimeout(timer.current);
    setActive(i);
  }

  return (
    <div className="@container">
      <ul
        ref={row}
        className={STRIP}
        style={STRIP_VARS}
        data-testid="featured-strip"
        // Touch pointers also "leave" when the finger lifts, so only the mouse resets on leave.
        onPointerLeave={(e) => { if (e.pointerType === "mouse") activate(null); }}
        onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) activate(null); }}
      >
        {picks.map((a, i) => (
          <li
            key={a.id}
            data-active={i === active || undefined}
            className={slotClass(i === active)}
            onPointerEnter={(e) => {
              pointer.current = e.pointerType;
              window.clearTimeout(timer.current);
              if (e.pointerType === "mouse" && i !== active) timer.current = window.setTimeout(() => setActive(i), HOVER_INTENT_MS);
            }}
            onPointerLeave={() => window.clearTimeout(timer.current)}
            onPointerDown={(e) => { pointer.current = e.pointerType; }}
            // Only KEYBOARD focus (:focus-visible) expands here. A tap also focuses the link, but
            // that is handled by the click below, so the first tap can expand instead of opening.
            onFocus={(e) => { if ((e.target as HTMLElement).matches(":focus-visible")) activate(i); }}
            onClickCapture={(e) => {
              if (i !== active && pointer.current !== "mouse" && window.matchMedia(WIDE).matches) {
                e.preventDefault(); // first tap expands; the next tap opens the auction
                activate(i);
              }
            }}
          >
            <CatalogueCard auction={a} active={i === active} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Data-loading placeholder with the strip's exact geometry (four equal small cards). */
function StripSkeleton() {
  return (
    <div className="@container" role="status" aria-busy="true" aria-label="Loading auctions">
      <ul className={STRIP} style={STRIP_VARS} aria-hidden>
        {Array.from({ length: 4 }).map((_, i) => (
          <li key={i} data-testid="auction-card-skeleton" className={cn(slotClass(false), i >= 2 && "hidden sm:block")}>
            <div className="grid gap-4">
              <Shimmer className={photoClass(false)} />
              <div className={TEXT_BOX}>
                <Shimmer className="h-6 w-4/5" />
                <Shimmer className="mt-1 h-3 w-2/5" />
                <Shimmer className="h-3 w-1/3" />
              </div>
            </div>
          </li>
        ))}
      </ul>
      <span className="sr-only">Loading auctions…</span>
    </div>
  );
}

/** Figma "Curated catalogue" card: photo, title, starting price and timing. */
function CatalogueCard({ auction, active }: { auction: AuctionPublic; active: boolean }) {
  const timing = useCardTiming(auction.status, auction.start_time, auction.end_time);
  const photo = auction.primary_image_url ?? auction.image_urls?.[0] ?? null;
  return (
    <article className="group relative grid gap-4">
      <div className={photoClass(active)}>
        {/* Shimmer while the photo downloads, fade-in when ready, "Photo unavailable" if it fails.
            One size for every state, so expanding a card never downloads the photo again. */}
        <ImageCarousel
          images={photo ? [{ url: photo, alt: auction.title }] : []}
          label={auction.title}
          sizes="(min-width: 768px) 40vw, 100vw"
          className="absolute inset-0"
          variant="card"
          imageClassName="transition-[transform,opacity] duration-500 group-hover:scale-[1.03] motion-reduce:transition-none"
        />
        <StatusBadge status={auction.status} className="pointer-events-none absolute left-3 top-3 z-10" />
      </div>
      <div className={TEXT_BOX}>
        <h3 className={cn("line-clamp-2 font-medium leading-snug transition-[font-size]", EASE,
                          "text-xl", active && "md:text-2xl")}>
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
