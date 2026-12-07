import Link from "next/link";

import { LOGO_AUREL as AUREL, LOGO_SEAL as SEAL, LOGO_SYMBOL as SYMBOL, LOGO_T as T } from "@/lib/brand-paths";
import { cn } from "@/lib/utils";

/*
 * AURELOT logo lockup (Figma 03, "AURELOT / Logo lockup", selected Ember direction).
 * Paths are the outlined vectors exported from the approved component, so the wordmark
 * renders identically without loading Bodoni Moda. The Ember symbol keeps #DA4C25 on light
 * backgrounds and #FF8056 on dark ones; the wordmark follows `currentColor` (Carbon / Paper).
 * Logo rules: minimum width 120px for the lockup, 16px for the symbol alone.
 */

type Tone = "light" | "dark";

/** Full lockup as a bare SVG (no link). `tone="dark"` = for Carbon backgrounds. */
export function LogoLockup({ tone = "light", className }: { tone?: Tone; className?: string }) {
  return (
    <svg
      viewBox="0 0 268 60"
      role="img"
      aria-label="AURELOT"
      className={cn("h-9 w-auto min-w-[120px]", tone === "dark" ? "text-white" : "text-carbon", className)}
    >
      <path d={SYMBOL} fill={tone === "dark" ? "#FF8056" : "#DA4C25"} />
      <path d={AUREL} fill="currentColor" />
      <path d={SEAL} fill="currentColor" stroke="currentColor" strokeWidth="0.42" />
      <path d={T} fill="currentColor" />
    </svg>
  );
}

/** The Ember symbol alone (favicon-sized marks, compact headers). */
export function EmberSymbol({ tone = "light", className }: { tone?: Tone; className?: string }) {
  return (
    <svg viewBox="6 10 31 39" aria-hidden className={cn("size-6 min-w-4", className)}>
      <path d={SYMBOL} fill={tone === "dark" ? "#FF8056" : "#DA4C25"} />
    </svg>
  );
}

/** Logo linking home (or to `href`). */
export function Brand({ className, href = "/", tone = "light" }: { className?: string; href?: string; tone?: Tone }) {
  return (
    <Link href={href} aria-label="AURELOT home" className={cn("inline-flex shrink-0 items-center", className)}>
      <LogoLockup tone={tone} />
    </Link>
  );
}
