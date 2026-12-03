"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { cn } from "@/lib/utils";

/** Page numbers to show: first, last, current ±1, with gaps marked as null. */
export function pageItems(page: number, pages: number): (number | null)[] {
  if (pages <= 9) return Array.from({ length: pages }, (_, i) => i + 1); // every page directly reachable
  const keep = new Set([1, pages, page - 1, page, page + 1].filter((p) => p >= 1 && p <= pages));
  const sorted = [...keep].sort((a, b) => a - b);
  const out: (number | null)[] = [];
  sorted.forEach((p, i) => {
    if (i > 0 && p - sorted[i - 1] > 1) out.push(null);
    out.push(p);
  });
  return out;
}

/** Numbered pagination with Previous / Next, current page highlighted. */
export function Pagination({ page, pages, onChange, label = "Pagination" }: {
  page: number; pages: number; onChange: (page: number) => void; label?: string;
}) {
  if (pages <= 1) return null;
  const btn = "inline-flex h-9 min-w-9 items-center justify-center gap-1 rounded-lg px-2.5 text-sm font-medium ring-1 ring-foreground/10 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40";
  return (
    <nav aria-label={label} className="flex flex-wrap items-center justify-center gap-1.5">
      <button type="button" className={cn(btn, "hover:bg-muted")} disabled={page <= 1} onClick={() => onChange(page - 1)}>
        <ChevronLeft className="size-4" aria-hidden /> Previous
      </button>
      {pageItems(page, pages).map((p, i) =>
        p === null ? (
          <span key={`gap-${i}`} className="px-1 text-muted-foreground" aria-hidden>…</span>
        ) : (
          <button key={p} type="button" aria-label={`Page ${p}`} aria-current={p === page ? "page" : undefined}
                  onClick={() => onChange(p)}
                  className={cn(btn, p === page ? "bg-primary text-primary-foreground ring-primary" : "hover:bg-muted")}>
            {p}
          </button>
        ),
      )}
      <button type="button" className={cn(btn, "hover:bg-muted")} disabled={page >= pages} onClick={() => onChange(page + 1)}>
        Next <ChevronRight className="size-4" aria-hidden />
      </button>
      <span className="w-full text-center text-xs text-muted-foreground sm:w-auto sm:pl-2" aria-live="polite">Page {page} of {pages}</span>
    </nav>
  );
}
