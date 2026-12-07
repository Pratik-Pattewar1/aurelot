import Link from "next/link";

import { LogoLockup } from "@/components/brand";

/*
 * "Full site footer" (Figma 02/05, shared by Landing and Marketplace).
 * Only real destinations are linked. The Figma "Elsewhere" and "Say hello" columns are
 * omitted until real profile URLs and a contact address exist (never invented).
 */
const PRODUCT = [
  { href: "/marketplace", label: "Browse auctions" },
  { href: "/#features", label: "Features" },
  { href: "/#how-it-works", label: "How it works" },
  { href: "/login", label: "Sign in" },
];

export function SiteFooter() {
  return (
    <footer className="bg-carbon text-white">
      <div className="page-container grid gap-12 py-14 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] md:py-16">
        <div className="grid content-start gap-5">
          <LogoLockup tone="dark" className="h-10" />
          <p className="max-w-sm text-sm leading-relaxed text-white/75">
            A sealed-bid auction marketplace where offers stay private and results can be verified.
          </p>
        </div>
        <nav aria-label="Footer" className="grid content-start gap-3 text-sm">
          <p className="font-medium">Product</p>
          <ul className="grid gap-2.5 text-white/75">
            {PRODUCT.map((l) => (
              <li key={l.href}>
                <Link href={l.href} className="transition-colors hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF8056]">
                  {l.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
      <div className="page-container flex flex-wrap items-center justify-between gap-3 border-t border-white/10 py-6 text-xs text-white/60">
        <p>© {new Date().getFullYear()} AURELOT. All rights reserved. Created by Pratik.</p>
        <Link href="/privacy" className="hover:text-white">Privacy</Link>
      </div>
    </footer>
  );
}
