"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useNow } from "@/lib/use-now";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

/** Seconds between email requests from this screen (Supabase also limits per address and per hour). */
export const EMAIL_COOLDOWN_SECONDS = 60;

/**
 * Cooldown shared by resend / recovery buttons. Every request, successful or not, starts the same
 * cooldown and shows the same neutral message, so the screen never reveals whether an address exists.
 */
export function useCooldown(startCooling = false) {
  const now = useNow();
  // Lazy initialiser runs once (on the client this component is mounted after the request was sent).
  const [until, setUntil] = useState(() => (startCooling ? Date.now() + EMAIL_COOLDOWN_SECONDS * 1000 : 0));
  const remaining = now === null ? 0 : Math.max(0, Math.ceil((until - now) / 1000));
  return { remaining, start: () => setUntil(Date.now() + EMAIL_COOLDOWN_SECONDS * 1000) };
}

export function verificationRedirect(next: string) {
  return `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`;
}

export function ResendVerification({ email, next, autoStart = false }: { email: string; next: string; autoStart?: boolean }) {
  const { remaining, start } = useCooldown(autoStart); // after sign-up the first email was just sent
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function resend() {
    setBusy(true);
    // Errors (including rate limits) are deliberately not shown differently: see useCooldown.
    await getSupabaseBrowserClient().auth.resend({
      type: "signup", email, options: { emailRedirectTo: verificationRedirect(next) },
    }).catch(() => undefined);
    setBusy(false);
    setSent(true);
    start();
  }

  return (
    <div className="grid gap-2 text-center">
      <Button type="button" variant="outline" onClick={resend} disabled={busy || remaining > 0 || !email} data-testid="resend-verification">
        {busy ? "Sending…" : remaining > 0 ? `Resend available in ${remaining}s` : "Resend verification email"}
      </Button>
      {sent && (
        <p className="text-xs text-muted-foreground" role="status">
          If this address still needs verification, a new email is on its way. Check spam and promotions too.
        </p>
      )}
    </div>
  );
}
