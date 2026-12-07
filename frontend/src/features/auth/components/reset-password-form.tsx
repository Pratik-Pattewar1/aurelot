"use client";

import { useEffect, useState } from "react";

import { AuthField, AuthHeading, AuthNotice, AuthSecondary, AuthSubmit, AuthTextLink, PasswordInput } from "@/features/auth/components/auth-ui";
import { isRecentRecovery } from "@/features/auth/oauth";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

const MIN_PASSWORD = 8;
type State = "checking" | "invalid" | "ready" | "done";

/**
 * Set a new password. Only a session that was just created from a password-recovery link may use
 * this page; after the change EVERY session is signed out, so the new password must be used.
 */
export function ResetPasswordForm() {
  const [state, setState] = useState<State>("checking");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    getSupabaseBrowserClient().auth.getSession().then(({ data }) => {
      const token = data.session?.access_token;
      if (alive) setState(token && isRecentRecovery(token, Math.floor(Date.now() / 1000)) ? "ready" : "invalid");
    });
    return () => { alive = false; };
  }, []);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    const confirm = String(form.get("confirm") ?? "");
    if (password.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`);
    if (password !== confirm) return setError("The two passwords do not match.");
    setBusy(true);
    const supabase = getSupabaseBrowserClient();
    const { error: updateError } = await supabase.auth.updateUser({ password });
    if (updateError) {
      setBusy(false);
      setError(
        updateError.code === "same_password" ? "Choose a password different from your previous one."
          : updateError.code === "weak_password" ? "That password is too weak. Use a longer password with mixed characters."
            : updateError.status === 401 || updateError.status === 403 ? "This reset session has expired. Request a new link."
              : "The password could not be changed. Please try again.",
      );
      return;
    }
    await supabase.auth.signOut({ scope: "global" }); // ends every session, including any opened by someone else
    setBusy(false);
    setState("done");
  }

  if (state === "checking") return <p className="text-[15px] text-muted-foreground" role="status">Checking your reset link…</p>;
  if (state === "invalid") {
    return (
      <div className="grid gap-7" data-testid="reset-invalid">
        <AuthHeading title="This reset link can no longer be used."
                     description="Reset links only work for a short time and only once. This page only works right after opening a password-reset link." />
        <AuthNotice tone="error" title="Link status">Expired, invalid or already used · cannot be used. Request a new link and use it straight away.</AuthNotice>
        <AuthSecondary href="/forgot-password">Request a new reset link</AuthSecondary>
        <AuthTextLink href="/login">Return to sign in</AuthTextLink>
      </div>
    );
  }
  if (state === "done") {
    return (
      <div className="grid gap-7" role="status" data-testid="reset-done">
        <AuthHeading title="Password updated." description="Your password was changed and every device was signed out. Sign in with your new password." />
        <AuthNotice tone="success">All sessions ended · New password active</AuthNotice>
        <AuthSecondary href="/login?reset=success">Go to sign in</AuthSecondary>
      </div>
    );
  }
  return (
    <div className="grid gap-7">
      <AuthHeading title="Choose a new password."
                   description="Your reset link is valid. Choose a new password for your AURELOT account. Afterwards every device is signed out." />
      <form onSubmit={onSubmit} className="grid gap-7">
        {error && <AuthNotice tone="error">{error}</AuthNotice>}
        <AuthField id="password" label="New password" required>
          <PasswordInput id="password" name="password" autoComplete="new-password" minLength={MIN_PASSWORD} invalid={Boolean(error)} />
        </AuthField>
        <AuthField id="confirm" label="Confirm new password" required
                   hint={`Password policy: at least ${MIN_PASSWORD} characters, and different from your previous password. Use Show to check what you typed.`}>
          <PasswordInput id="confirm" name="confirm" autoComplete="new-password" invalid={Boolean(error)} describedBy="confirm-hint" />
        </AuthField>
        <AuthSubmit pending={busy} pendingLabel="Saving…">Set new password</AuthSubmit>
        <AuthTextLink href="/login">Return to sign in</AuthTextLink>
      </form>
    </div>
  );
}
