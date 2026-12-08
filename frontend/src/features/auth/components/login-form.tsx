"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { AccountTypeTabs, destinationFor, roleMismatch, type AccountType } from "@/features/auth/account-type";
import { AuthField, AuthNotice, AuthSubmit, AuthTextLink, authInput, MethodDivider, PasswordInput } from "@/features/auth/components/auth-ui";
import { ResendVerification } from "@/features/auth/components/email-actions";
import { GoogleButton, PreviouslyUsed, rememberMethod, useLastMethod } from "@/features/auth/components/google-button";
import { OAUTH_ERRORS } from "@/features/auth/oauth";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { ApiError } from "@/lib/api/client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

const BAD_CREDENTIALS = "Email or password is incorrect. Please try again.";
const SUSPENDED = "This account has been suspended by the platform owner. Contact support if you think this is a mistake.";

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [tab, setTab] = useState<AccountType>(searchParams.get("type") === "admin" ? "admin" : "user");
  const [unverified, setUnverified] = useState<string | null>(null); // email awaiting verification
  const lastMethod = useLastMethod();

  const callbackError = searchParams.get("error");

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setUnverified(null);
    setPending(true);

    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    const { error: signInError } = await getSupabaseBrowserClient().auth.signInWithPassword({
      email,
      password: String(form.get("password") ?? ""),
    });

    if (signInError) {
      setPending(false);
      if (signInError.code === "email_not_confirmed") setUnverified(email);
      setError(
        signInError.code === "email_not_confirmed"
          ? OAUTH_ERRORS.email_not_confirmed
          : signInError.code === "user_banned"
            ? SUSPENDED
            : BAD_CREDENTIALS,
      );
      return;
    }

    try {
      // The role is verified by FastAPI; the selected option never grants anything. A mismatch
      // (e.g. a User choosing "Sign in as Admin") ends the session immediately.
      const { path, role } = await destinationFor(safeNextPath(searchParams.get("next")), searchParams.has("next"));
      const mismatch = roleMismatch(tab, role);
      if (mismatch) {
        await getSupabaseBrowserClient().auth.signOut();
        setPending(false);
        setError(mismatch);
        return;
      }
      rememberMethod("password");
      router.replace(path);
      router.refresh();
    } catch (e) {
      await getSupabaseBrowserClient().auth.signOut();
      setPending(false);
      // FastAPI refuses unverified email accounts too (defence in depth if Supabase lets one through).
      if (e instanceof ApiError && e.code === "email_not_confirmed") setUnverified(email);
      setError(
        e instanceof ApiError && e.code === "account_suspended" ? SUSPENDED
          : e instanceof ApiError && e.code === "email_not_confirmed" ? OAUTH_ERRORS.email_not_confirmed
            : "Could not load your account. Please try again.",
      );
    }
  }

  const registerHref = `/register?type=${tab}${searchParams.get("next") ? `&next=${encodeURIComponent(safeNextPath(searchParams.get("next")))}` : ""}`;

  const shownError = error ?? (callbackError
    ? callbackError === "suspended"
      ? SUSPENDED
      : (OAUTH_ERRORS[callbackError] ?? "That sign-in link is invalid or has expired. Please sign in again.")
    : null);
  const fieldError = error === BAD_CREDENTIALS;

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate={false}>
      <AccountTypeTabs value={tab} onChange={setTab} mode="signin" />
      {searchParams.get("reset") === "success" && !error && (
        <AuthNotice tone="success" title="Password updated.">
          <span data-testid="reset-success">Your password was changed. Sign in with your new password.</span>
        </AuthNotice>
      )}
      {searchParams.get("deleted") === "1" && !error && (
        <AuthNotice tone="success">Your account has been deleted.</AuthNotice>
      )}
      {shownError && <AuthNotice tone="error">{shownError}</AuthNotice>}
      {unverified && <ResendVerification email={unverified} next={safeNextPath(searchParams.get("next"))} />}

      {/* Email and password first; Google below the divider. */}
      <AuthField id="email" label="Email address" required error={fieldError ? "Check your details and try again." : null}>
        <input id="email" name="email" type="email" autoComplete="email" required placeholder="you@example.com"
               aria-invalid={fieldError || undefined} aria-describedby={fieldError ? "email-error" : undefined} className={authInput} />
      </AuthField>

      <div className="grid gap-2">
        <AuthField id="password" label="Password" required>
          <PasswordInput id="password" name="password" autoComplete="current-password" invalid={fieldError} />
        </AuthField>
        <div className="flex items-center justify-between gap-3">
          <span>{lastMethod === "password" && <PreviouslyUsed />}</span>
          <AuthTextLink href="/forgot-password">Forgot password?</AuthTextLink>
        </div>
      </div>

      <AuthSubmit pending={pending} pendingLabel="Signing in…">{tab === "admin" ? "Sign in as Admin" : "Sign in"}</AuthSubmit>

      <MethodDivider label="Or continue with" />

      <GoogleButton type={tab} mode="signin" next={searchParams.get("next")} lastMethod={lastMethod} />

      <p className="text-center text-[15px] text-carbon/80">
        New to AURELOT? <AuthTextLink href={registerHref}>Create account</AuthTextLink>
      </p>
    </form>
  );
}
