"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { AuthField, AuthHeading, AuthNotice, AuthSecondary, AuthSubmit, AuthTextLink, authInput } from "@/features/auth/components/auth-ui";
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

  if (sentTo) {
    return (
      <div className="grid gap-7">
        <AuthHeading title="Check your inbox."
                     description="If an account exists for the address you entered, a reset link will arrive shortly. Follow it to choose a new password." />
        <AuthNotice title="Email delivery">
          <span data-testid="reset-sent">To <span className="font-medium text-carbon">{sentTo}</span>. Check your spam folder too. The link works once and expires after one hour.</span>
        </AuthNotice>
        <form onSubmit={onSubmit} className="grid gap-4">
          <input type="hidden" name="email" value={sentTo} />
          <AuthSubmit pending={busy} pendingLabel="Sending…" disabled={remaining > 0}>
            {remaining > 0 ? `Send again in ${remaining}s` : "Send another link"}
          </AuthSubmit>
        </form>
        <AuthSecondary href="/login">Return to sign in</AuthSecondary>
        <button type="button" onClick={() => setSentTo(null)} className="w-fit text-[15px] text-oxblood underline-offset-4 hover:underline">
          Use another email address
        </button>
      </div>
    );
  }

  return (
    <div className="grid gap-7">
      <AuthHeading title="Reset your password."
                   description="Enter the email address you use for AURELOT. We’ll send you a password-reset link." />
      {linkError && (
        <AuthNotice tone="error" title="This reset link can no longer be used.">
          It is invalid, has expired or was already used. Request a new one below and open the newest email in the same browser.
        </AuthNotice>
      )}
      <form onSubmit={onSubmit} className="grid gap-7">
        <AuthField id="email" label="Email address" required hint="* Required field">
          <input id="email" name="email" type="email" autoComplete="email" required placeholder="you@example.com" aria-describedby="email-hint" className={authInput} />
        </AuthField>
        <AuthSubmit pending={busy} pendingLabel="Sending…" disabled={remaining > 0}>
          {remaining > 0 ? `Send again in ${remaining}s` : "Send password-reset link"}
        </AuthSubmit>
      </form>
      <p className="bg-stone p-4 text-sm text-carbon/80">
        Signed up with Google? Your password is managed by Google, not by AURELOT. Use <span className="font-medium">Sign in with
        Google</span> on the sign-in page, or reset it in your Google Account.
      </p>
      <AuthTextLink href="/login">Return to sign in</AuthTextLink>
    </div>
  );
}
