"use client";

import Image from "next/image";
import { useState } from "react";

import type { AuctionImage } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export function Gallery({ images, title, category }: { images: AuctionImage[]; title: string; category: string }) {
  const [index, setIndex] = useState(0);
  const current = images[Math.min(index, images.length - 1)];

  if (!current) {
    return (
      <div className="relative grid aspect-[16/10] place-items-center overflow-hidden rounded-2xl bg-gradient-to-br from-primary/90 to-primary text-primary-foreground">
        <span className="font-heading text-6xl opacity-80">{category}</span>
      </div>
    );
  }

  return (
    <div className="grid gap-3">
      <div className="relative aspect-[16/10] overflow-hidden rounded-2xl bg-muted ring-1 ring-foreground/10">
        <Image
          key={current.id}
          src={current.url}
          alt={current.alt_text || title}
          fill
          priority
          sizes="(min-width: 1024px) 700px, 100vw"
          className="object-contain"
        />
      </div>
      {images.length > 1 && (
        <ul className="flex gap-2 overflow-x-auto pb-1" aria-label="Photos">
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
                <Image src={img.url} alt="" fill sizes="64px" className="object-cover" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
