"use client";

import { usePathname } from "next/navigation";

/* Left-column headline per screen, as approved in Figma 04. */
const HEADLINES: Record<string, [string, string]> = {
  "/login": ["Return to", "your next offer."],
  "/register": ["Your next offer", "starts here."],
};

export function AuthHeadline() {
  const [a, b] = HEADLINES[usePathname()] ?? ["A simple way", "back in."];
  return <p className="font-heading text-[46px] leading-[1.05] tracking-tight xl:text-[52px]" aria-hidden>{a}<br />{b}</p>;
}
