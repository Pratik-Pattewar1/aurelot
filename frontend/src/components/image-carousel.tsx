"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import Image from "next/image";
import { useRef, useState } from "react";

import { cn } from "@/lib/utils";

export interface CarouselImage {
  url: string;
  alt: string;
}

/**
 * Image carousel: previous/next arrows, one dot per image (active highlighted),
 * swipe on touch devices and arrow keys when focused. With a single image no
 * controls are shown. Only the active image is mounted, so 100+ cards stay light.
 * Controls sit above a card's stretched link and stop event propagation, so using
 * them never opens the auction.
 */
export function ImageCarousel({
  images, sizes, className, imageClassName, priority = false, fallback, label = "Photos", onIndexChange, index: controlled,
}: {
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
  const [inner, setIndex] = useState(0);
  const index = controlled ?? inner;
  const touchX = useRef<number | null>(null);
  const count = images.length;
  const current = images[Math.min(index, count - 1)];

  function go(next: number) {
    const i = (next + count) % count;
    setIndex(i);
    onIndexChange?.(i);
  }

  const stop = (e: React.SyntheticEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  if (!current) return <div className={cn("relative overflow-hidden", className)}>{fallback}</div>;

  return (
    <div
      className={cn("group/carousel relative overflow-hidden", className)}
      role={count > 1 ? "group" : undefined}
      aria-roledescription={count > 1 ? "carousel" : undefined}
      aria-label={count > 1 ? `${label}: image ${index + 1} of ${count}` : undefined}
      tabIndex={count > 1 ? 0 : undefined}
      onKeyDown={count > 1 ? (e) => {
        if (e.key === "ArrowLeft") { stop(e); go(index - 1); }
        if (e.key === "ArrowRight") { stop(e); go(index + 1); }
      } : undefined}
      onTouchStart={count > 1 ? (e) => { touchX.current = e.touches[0].clientX; } : undefined}
      onTouchEnd={count > 1 ? (e) => {
        if (touchX.current === null) return;
        const dx = e.changedTouches[0].clientX - touchX.current;
        touchX.current = null;
        if (Math.abs(dx) > 40) go(index + (dx < 0 ? 1 : -1));
      } : undefined}
    >
      <Image key={current.url} src={current.url} alt={current.alt} fill sizes={sizes} priority={priority}
             className={cn("object-cover", imageClassName)} />

      {count > 1 && (
        <>
          {(["prev", "next"] as const).map((dir) => (
            <button
              key={dir}
              type="button"
              aria-label={dir === "prev" ? "Previous photo" : "Next photo"}
              onClick={(e) => { stop(e); go(index + (dir === "prev" ? -1 : 1)); }}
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
                aria-selected={i === index}
                aria-label={`Photo ${i + 1} of ${count}`}
                onClick={(e) => { stop(e); go(i); }}
                className={cn(
                  "size-2 rounded-full ring-1 ring-black/20 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  i === index ? "w-4 bg-white" : "bg-white/55 hover:bg-white/80",
                )}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
