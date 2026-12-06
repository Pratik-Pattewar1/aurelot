"use client";

import { CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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

  if (state === "checking") return <p className="text-sm text-muted-foreground" role="status">Checking your reset link…</p>;
  if (state === "invalid") {
    return (
      <div className="grid gap-4" data-testid="reset-invalid">
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            This page only works right after opening a password-reset link, and each link works once. The link may have
            expired or already been used.
          </AlertDescription>
        </Alert>
        <Link href="/forgot-password" className="text-sm font-medium underline-offset-4 hover:underline">Request a new reset link</Link>
      </div>
    );
  }
  if (state === "done") {
    return (
      <div className="grid gap-4 text-center" role="status" data-testid="reset-done">
        <CheckCircle2 className="mx-auto size-10 text-brass" aria-hidden />
        <h2 className="font-heading text-2xl">Password updated</h2>
        <p className="text-sm text-muted-foreground">
          Your password was changed and every device was signed out. Sign in with your new password.
        </p>
        <Link href="/login?reset=success" className="text-sm font-medium underline-offset-4 hover:underline">Go to sign in</Link>
      </div>
    );
  }
  return (
    <form onSubmit={onSubmit} className="grid gap-5">
      {error && (
        <Alert variant="destructive" role="alert"><AlertDescription>{error}</AlertDescription></Alert>
      )}
      <div className="grid gap-2">
        <Label htmlFor="password">New password</Label>
        <Input id="password" name="password" type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} className="h-10" />
        <p className="text-xs text-muted-foreground">At least {MIN_PASSWORD} characters.</p>
      </div>
      <div className="grid gap-2">
        <Label htmlFor="confirm">Confirm new password</Label>
        <Input id="confirm" name="confirm" type="password" autoComplete="new-password" required className="h-10" />
      </div>
      <Button type="submit" size="lg" className="h-10" disabled={busy}>{busy ? "Saving…" : "Set new password"}</Button>
    </form>
  );
}
