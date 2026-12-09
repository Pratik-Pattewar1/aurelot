"use client";

import { ChevronLeft, ChevronRight, ImageOff } from "lucide-react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

export interface CarouselImage {
  url: string;
  alt: string;
}

/** The auction-CARD "no photo" state: no photo uploaded, or the photo failed to load. */
export function PhotoUnavailable({ className }: { className?: string }) {
  return (
    <div className={cn("absolute inset-0 grid place-items-center bg-plinth/60 text-muted-foreground", className)} role="img" aria-label="Photo unavailable">
      <span className="grid justify-items-center gap-1.5 text-xs">
        <ImageOff className="size-6" aria-hidden />
        Photo unavailable
      </span>
    </div>
  );
}

/**
 * Image carousel with skeleton loading and flicker-free transitions.
 *
 * - While the first photo loads: a neutral shimmering skeleton (never a coloured placeholder).
 * - On Next/Previous: the current photo stays on screen until the requested one has loaded
 *   AND decoded, then they crossfade. Only the requested photo and its immediate neighbours
 *   are mounted, so neighbours preload (through the same optimised, browser-cached URLs)
 *   without downloading the whole gallery. Rapid clicks simply retarget the pending photo.
 * - A photo that fails shows a neutral "Photo unavailable" state (no endless animation).
 * - `priority` (above-the-fold cards): the first photo loads eagerly at high fetch priority;
 *   every other photo is lazy-loaded.
 * - One photo: no arrows or dots. Controls stop propagation, so they never open the auction.
 */
export function ImageCarousel({
  images, sizes, className, imageClassName, priority = false, fallback, label = "Photos", onIndexChange, index: controlled, href,
  variant = "default",
}: {
  /** "card": auction-card shimmer and "Photo unavailable" state. "default" (detail gallery, admin
   *  image manager): the original skeleton, failure overlay and empty state. */
  variant?: "default" | "card";
  /** When set, clicking the photo area opens this URL (cards): same destination as the card's title link. */
  href?: string;
  images: CarouselImage[];
  sizes: string;
  className?: string;
  imageClassName?: string;
  priority?: boolean;
  fallback?: React.ReactNode;
  label?: string;
  onIndexChange?: (index: number) => void;
  /** Optional controlled index (e.g. to sync with a thumbnail strip). */
  index?: number;
}) {
  const count = images.length;
  const router = useRouter();
  // Mouse/touch convenience only: keyboard users reach the same page through the card's title link,
  // so the photo area is not an extra tab stop and no interactive element is nested in a link.
  const open = href ? (e: React.MouseEvent) => { if (!e.defaultPrevented) router.push(href); } : undefined;
  const [inner, setInner] = useState(0);
  const target = Math.min(controlled ?? inner, Math.max(count - 1, 0));
  const [shown, setShown] = useState(target);            // photo currently on screen
  const [leaving, setLeaving] = useState<number | null>(null); // previous photo, fading out
  const [failed, setFailed] = useState<Set<string>>(() => new Set());
  // Photos loaded AND decoded by THIS carousel's own <img> elements. Loaded photos stay mounted,
  // so returning to them is instant (no re-request, no repaint gap).
  const [loaded, setLoaded] = useState<Set<string>>(() => new Set());
  const [slow, setSlow] = useState(false);
  const touchX = useRef<number | null>(null);
  const targetRef = useRef(target);
  const [prevTarget, setPrevTarget] = useState(target);

  const url = (i: number) => images[i]?.url ?? "";
  const ready = (i: number) => loaded.has(url(i));

  // Retarget (adjusting state while rendering): switch at once if the requested photo is already
  // decoded; otherwise keep showing the current one until it loads (see onLoaded).
  if (target !== prevTarget) {
    setPrevTarget(target);
    setSlow(false);
    if (ready(target) || failed.has(url(target))) {
      setLeaving(shown);
      setShown(target);
    }
  }

  useEffect(() => {
    targetRef.current = target;
    if (target === shown) return;
    const t = window.setTimeout(() => setSlow(true), 350); // only a genuinely slow load shows the skeleton
    return () => window.clearTimeout(t);
  }, [target, shown]);

  useEffect(() => {
    if (leaving === null) return;
    const t = window.setTimeout(() => setLeaving(null), 320);
    return () => window.clearTimeout(t);
  }, [leaving]);

  function onLoaded(i: number, img: HTMLImageElement) {
    // next/image replays a load that finished before hydration; a photo that had already FAILED
    // also reports "complete" (0 px wide). It re-requests that photo, whose error handler then
    // marks it failed, so never count a 0 px image as loaded (it would show a broken icon).
    if (img.naturalWidth === 0) return;
    const u = url(i);
    const done = () => {
      setLoaded((prev) => (prev.has(u) ? prev : new Set(prev).add(u)));
      if (i === targetRef.current && i !== shown) {
        setLeaving(shown);
        setShown(i);
        setSlow(false);
      }
    };
    if (typeof img.decode === "function") img.decode().then(done, done);
    else done();
  }

  function onFailed(i: number) {
    setFailed((prev) => new Set(prev).add(url(i)));
    if (i === targetRef.current) {
      setLeaving(shown);
      setShown(i);
      setSlow(false);
    }
  }

  function go(next: number) {
    const i = (next + count) % count;
    setInner(i);
    onIndexChange?.(i);
  }

  const stop = (e: React.SyntheticEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  if (count === 0) {
    return <div className={cn("relative overflow-hidden bg-muted", href && "cursor-pointer", className)} onClick={open}>{fallback ?? (variant === "card" ? <PhotoUnavailable /> : null)}</div>;
  }

  const mounted = new Set<number>([shown, target]);
  if (leaving !== null) mounted.add(leaving);
  images.forEach((img, i) => { if (loaded.has(img.url)) mounted.add(i); }); // keep loaded photos painted
  if (count > 1) {
    mounted.add((target + 1) % count);
    mounted.add((target - 1 + count) % count);
  }
  const shownFailed = failed.has(url(shown));
  const showSkeleton = (!ready(shown) && !shownFailed) || (slow && target !== shown);

  return (
    <div
      className={cn("group/carousel relative overflow-hidden bg-muted", href && "cursor-pointer", className)}
      onClick={open}
      role={count > 1 ? "group" : undefined}
      aria-roledescription={count > 1 ? "carousel" : undefined}
      aria-label={count > 1 ? `${label}: image ${target + 1} of ${count}` : undefined}
      aria-busy={showSkeleton || undefined}
      tabIndex={count > 1 ? 0 : undefined}
      onKeyDown={count > 1 ? (e) => {
        if (e.key === "ArrowLeft") { stop(e); go(target - 1); }
        if (e.key === "ArrowRight") { stop(e); go(target + 1); }
      } : undefined}
      onTouchStart={count > 1 ? (e) => { touchX.current = e.touches[0].clientX; } : undefined}
      onTouchEnd={count > 1 ? (e) => {
        if (touchX.current === null) return;
        const dx = e.changedTouches[0].clientX - touchX.current;
        touchX.current = null;
        if (Math.abs(dx) > 40) go(target + (dx < 0 ? 1 : -1));
      } : undefined}
    >
      {/* Shimmer skeleton underneath: visible (and animating) only while the photo on screen is still loading. */}
      <div aria-hidden data-testid="photo-skeleton" data-active={showSkeleton || undefined} data-idle={showSkeleton ? undefined : ""}
           className={cn(variant === "card" ? "card-shimmer" : "image-skeleton", "absolute inset-0 transition-opacity duration-300",
                         showSkeleton ? "opacity-100" : "opacity-0")} />

      {[...mounted].map((i) => {
        const u = url(i);
        if (failed.has(u)) return null;
        const visible = i === shown && ready(i);
        return (
          <Image
            key={u}
            src={u}
            alt={i === shown ? images[i].alt : ""}
            aria-hidden={i !== shown}
            fill
            sizes={sizes}
            // Card data arrives after hydration, so a <head> preload cannot help: the first photo of an
            // above-the-fold card loads eagerly at high priority instead (Next 16 guidance).
            loading={priority && i === 0 ? "eager" : "lazy"}
            fetchPriority={priority && i === 0 ? "high" : undefined}
            onLoad={(e) => onLoaded(i, e.currentTarget)}
            onError={() => onFailed(i)}
            // True crossfade: the outgoing photo stays fully opaque underneath while the new one fades in on top.
            className={cn("object-cover transition-opacity duration-300 motion-reduce:transition-none",
                          visible ? "z-[1] opacity-100" : i === leaving && ready(i) ? "z-0 opacity-100" : "opacity-0",
                          imageClassName)}
          />
        );
      })}

      {shownFailed && (variant === "card" ? <PhotoUnavailable className="z-[2]" /> : (
        <div className="absolute inset-0 grid place-items-center text-muted-foreground" role="img" aria-label="Photo unavailable">
          <span className="grid justify-items-center gap-1 text-xs"><ImageOff className="size-6" aria-hidden />Photo unavailable</span>
        </div>
      ))}

      {count > 1 && (
        <>
          {(["prev", "next"] as const).map((dir) => (
            <button
              key={dir}
              type="button"
              aria-label={dir === "prev" ? "Previous photo" : "Next photo"}
              onClick={(e) => { stop(e); go(target + (dir === "prev" ? -1 : 1)); }}
              className={cn(
                "absolute top-1/2 z-20 grid size-8 -translate-y-1/2 place-items-center rounded-full bg-background/85 text-foreground shadow-sm ring-1 ring-foreground/10 backdrop-blur transition hover:bg-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:opacity-0 sm:group-hover/carousel:opacity-100 sm:group-focus-within/carousel:opacity-100",
                dir === "prev" ? "left-2" : "right-2",
              )}
            >
              {dir === "prev" ? <ChevronLeft className="size-4" aria-hidden /> : <ChevronRight className="size-4" aria-hidden />}
            </button>
          ))}
          <div className="absolute inset-x-0 bottom-2.5 z-20 flex justify-center gap-1.5" role="tablist" aria-label="Choose photo">
            {images.map((img, i) => (
              <button
                key={img.url}
                type="button"
                role="tab"
                aria-selected={i === target}
                aria-label={`Photo ${i + 1} of ${count}`}
                onClick={(e) => { stop(e); go(i); }}
                className={cn(
                  "size-2 rounded-full ring-1 ring-black/20 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  i === target ? "w-4 bg-white" : "bg-white/55 hover:bg-white/80",
                )}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
