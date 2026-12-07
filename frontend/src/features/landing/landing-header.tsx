"use client";

import { ArrowRight, Menu, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Brand } from "@/components/brand";
import { useMe } from "@/features/auth/hooks/use-me";
import { cn } from "@/lib/utils";

/* Figma 02 "Navigation": logo, in-page anchors, Sign in. Signed-in visitors get a link back into the app. */
const LINKS = [
  { href: "#auctions", label: "Auctions" },
  { href: "#how-it-works", label: "How it works" },
  { href: "#trust", label: "Trust" },
  { href: "#faq", label: "FAQ" },
];

export function LandingHeader() {
  const { data: me } = useMe();
  const [open, setOpen] = useState(false);
  const home = me ? (me.role === "owner" ? "/owner" : me.role === "admin" ? "/admin" : "/marketplace") : null;

  return (
    <header className="bg-stone">
      <div className="page-container flex h-[76px] items-center justify-between gap-4 sm:h-[104px]">
        <Brand className="[&_svg]:h-9 sm:[&_svg]:h-11" />
        <nav aria-label="Homepage" className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="rounded-sm px-3.5 py-2.5 text-[15px] hover:bg-plinth/70 focus-visible:outline-2 focus-visible:outline-oxblood">
              {l.label}
            </a>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <Link href={home ?? "/login"} className="inline-flex items-center gap-3 rounded-sm px-2 py-2 text-[15px] font-medium hover:text-oxblood">
            {home ? "Open AURELOT" : "Sign in"} <ArrowRight className="size-5" aria-hidden />
          </Link>
          <button type="button" className="grid size-10 place-items-center rounded-sm hover:bg-plinth md:hidden" aria-expanded={open}
                  aria-controls="landing-menu" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen((o) => !o)}>
            {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
          </button>
        </div>
      </div>
      <nav id="landing-menu" aria-label="Homepage" className={cn("page-container grid gap-1 pb-4 md:hidden", !open && "hidden")}>
        {LINKS.map((l) => (
          <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-sm px-3 py-3 text-[15px] hover:bg-plinth">{l.label}</a>
        ))}
      </nav>
    </header>
  );
}
