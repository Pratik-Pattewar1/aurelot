"use client";

import { ImageOff } from "lucide-react";
import Image from "next/image";
import { useState } from "react";

import { ImageCarousel } from "@/components/image-carousel";
import type { AuctionImage } from "@/lib/api/types";
import { cn } from "@/lib/utils";

/** Detail-page gallery: carousel (arrows, dots, swipe, keys) synced with a thumbnail strip. */
export function Gallery({ images, title, category }: { images: AuctionImage[]; title: string; category: string }) {
  const [index, setIndex] = useState(0);
  const slides = images.map((img, i) => ({ url: img.url, alt: img.alt_text || (i === 0 ? title : `${title}, photo ${i + 1}`) }));

  return (
    <div className="grid gap-3">
      <ImageCarousel
        images={slides}
        index={Math.min(index, Math.max(slides.length - 1, 0))}
        onIndexChange={setIndex}
        label={title}
        priority
        sizes="(min-width: 1024px) 700px, 100vw"
        imageClassName="object-contain"
        className="aspect-[16/10] rounded-2xl bg-muted ring-1 ring-foreground/10"
        fallback={
          <div className="grid size-full place-items-center text-muted-foreground" role="img" aria-label="No photo for this listing">
            <span className="grid justify-items-center gap-2 text-sm"><ImageOff className="size-8" aria-hidden />No photo · {category}</span>
          </div>
        }
      />
      {images.length > 1 && (
        <ul className="flex gap-2 overflow-x-auto pb-1" aria-label="Photo thumbnails">
          {images.map((img, i) => (
            <li key={img.id}>
              <button
                type="button"
                onClick={() => setIndex(i)}
                aria-label={`Show photo ${i + 1} of ${images.length}`}
                aria-current={i === index}
                className={cn(
                  "relative block size-16 overflow-hidden rounded-lg ring-1 ring-foreground/10 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  i === index ? "ring-2 ring-brass" : "opacity-70 hover:opacity-100",
                )}
              >
                <Image src={img.url} alt="" fill sizes="64px" loading="lazy" className="bg-muted object-cover" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
