import Link from "next/link";

import { cn } from "@/lib/utils";

/** Wordmark with a small wax-seal glyph. */
export function Brand({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link
      href={href}
      className={cn("group inline-flex items-center gap-2.5 font-heading text-xl tracking-tight", className)}
    >
      <span
        aria-hidden
        className="grid size-7 place-items-center rounded-full bg-brass text-brass-foreground shadow-[inset_0_-2px_0_rgb(0_0_0/0.15)] transition-transform group-hover:rotate-12"
      >
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M4 8l8 5 8-5" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="4" y="6" width="16" height="12" rx="2" />
        </svg>
      </span>
      Silent Bid
    </Link>
  );
}
