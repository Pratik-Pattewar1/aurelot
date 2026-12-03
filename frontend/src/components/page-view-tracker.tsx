"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { useMe } from "@/features/auth/hooks/use-me";
import { env } from "@/lib/env";

const KEY = "sbn_vid";

/** A random, first-party visitor id (not linked to the account). Null if storage is unavailable. */
function visitorId(): string | null {
  try {
    let id = window.localStorage.getItem(KEY);
    if (!id) {
      id = crypto.randomUUID();
      window.localStorage.setItem(KEY, id);
    }
    return id;
  } catch {
    return null;
  }
}

/**
 * Anonymous page-view beacon for the Owner Dashboard. Sends the path (the server
 * keeps only a normalised route), a random visitor id and a signed-in flag.
 * Honours Do-Not-Track / Global Privacy Control; failures are ignored.
 */
export function PageViewTracker() {
  const pathname = usePathname();
  const { data: me, isPending } = useMe();

  useEffect(() => {
    if (isPending || !pathname) return;
    const nav = navigator as Navigator & { globalPrivacyControl?: boolean };
    if (nav.doNotTrack === "1" || nav.globalPrivacyControl) return;
    const id = visitorId();
    if (!id) return;
    const referrer = document.referrer && !document.referrer.startsWith(window.location.origin) ? document.referrer : null;
    void fetch(`${env.apiUrl}/telemetry/pageview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: pathname, visitor_id: id, signed_in: Boolean(me), referrer }),
      keepalive: true,
    }).catch(() => undefined);
  }, [pathname, isPending, me]);

  return null;
}
