"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCooldown } from "@/features/auth/components/email-actions";
import { RESET_PATH } from "@/features/auth/oauth";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

/**
 * Request a password-reset email. The answer is identical whether or not the address has an
 * account (and whether or not Supabase rate-limited it), so the page reveals nothing about accounts.
 */
export function ForgotPasswordForm() {
  const searchParams = useSearchParams();
  const linkError = searchParams.get("error") === "link_invalid";
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { remaining, start } = useCooldown();

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("email") ?? "").trim();
    if (!email) return;
    setBusy(true);
    await getSupabaseBrowserClient().auth.resetPasswordForEmail(email, {
      redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(RESET_PATH)}`,
    }).catch(() => undefined);
    setBusy(false);
    setSentTo(email);
    start();
  }

  return (
    <div className="grid gap-5">
      {linkError && !sentTo && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            That reset link is invalid, has expired or was already used. Request a new one below. Open the newest
            email, in the same browser you requested it from.
          </AlertDescription>
        </Alert>
      )}
      {sentTo ? (
        <div className="grid gap-3 rounded-xl border bg-muted/30 p-4 text-sm" role="status" data-testid="reset-sent">
          <MailCheck className="size-6 text-brass" aria-hidden />
          <p>
            If an account with a password exists for <span className="font-medium">{sentTo}</span>, we have sent a link to
            reset it. The link works once and expires after one hour.
          </p>
          <p className="text-muted-foreground">Nothing arrived after a few minutes? Check spam, or request another link.</p>
        </div>
      ) : null}
      <form onSubmit={onSubmit} className="grid gap-4">
        <div className="grid gap-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" name="email" type="email" autoComplete="email" required className="h-10" />
        </div>
        <Button type="submit" size="lg" className="h-10" disabled={busy || remaining > 0}>
          {busy ? "Sending…" : remaining > 0 ? `Send again in ${remaining}s` : sentTo ? "Send another link" : "Send reset link"}
        </Button>
      </form>
      <p className="rounded-lg bg-muted/40 p-3 text-xs text-muted-foreground">
        Signed up with Google? Your password is managed by Google, not by Silent Bid. Use <span className="font-medium">Continue
        with Google</span> on the sign-in page, or reset it at your Google Account.
      </p>
      <p className="text-center text-sm text-muted-foreground">
        Remembered it?{" "}
        <Link href="/login" className="font-medium text-foreground underline-offset-4 hover:underline">Back to sign in</Link>
      </p>
    </div>
  );
}
