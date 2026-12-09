"use client";

import { usePathname } from "next/navigation";

import { useMe } from "@/features/auth/hooks/use-me";

/** App pages that show the full site footer, to signed-OUT visitors only. */
const FOOTER_PATHS = new Set(["/marketplace"]);

/**
 * Whether the full site footer belongs on this app page. The landing page (/) renders its own
 * footer; the auth pages have their own layout without one.
 * - Only the public Marketplace, and only for a visitor with NO session (useMe resolved to null).
 * - Signed-in users (bidder, admin, owner) never see it, and every other app page ends with its content.
 * - While the session is still being checked it stays hidden, so a signed-in user never sees it flash.
 *   A failed profile request also means a session exists, so it stays hidden then too.
 */
export function footerVisible(pathname: string, me: { isSuccess: boolean; data: unknown }): boolean {
  return FOOTER_PATHS.has(pathname) && me.isSuccess && me.data === null;
}

export function FooterGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const me = useMe();
  return footerVisible(pathname, me) ? <>{children}</> : null;
}
