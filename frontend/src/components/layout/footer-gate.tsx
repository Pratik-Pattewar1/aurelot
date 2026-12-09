"use client";

import { usePathname } from "next/navigation";

/**
 * Shows the full site footer (passed in as children, still server-rendered) only on the app pages
 * listed here. The landing page (/) renders its own footer; every other app page ends with its content.
 */
const FOOTER_PATHS = new Set(["/marketplace"]);

export function FooterGate({ children }: { children: React.ReactNode }) {
  return FOOTER_PATHS.has(usePathname()) ? <>{children}</> : null;
}
