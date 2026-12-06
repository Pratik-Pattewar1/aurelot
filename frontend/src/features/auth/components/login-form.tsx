"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AccountTypeTabs, destinationFor, roleMismatch, type AccountType } from "@/features/auth/account-type";
import { ResendVerification } from "@/features/auth/components/email-actions";
import { GoogleButton, OrDivider, PreviouslyUsed, rememberMethod, useLastMethod } from "@/features/auth/components/google-button";
import { OAUTH_ERRORS } from "@/features/auth/oauth";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { ApiError } from "@/lib/api/client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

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
            : "Incorrect email or password.",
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

  return (
    <form onSubmit={onSubmit} className="grid gap-5" noValidate={false}>
      <AccountTypeTabs value={tab} onChange={setTab} mode="signin" />
      {searchParams.get("reset") === "success" && !error && (
        <Alert role="status" data-testid="reset-success">
          <AlertDescription>Your password was changed. Sign in with your new password.</AlertDescription>
        </Alert>
      )}
      {searchParams.get("deleted") === "1" && !error && (
        <Alert role="status"><AlertDescription>Your account has been deleted.</AlertDescription></Alert>
      )}
      {(error || callbackError) && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            {error ??
              (callbackError === "suspended"
                ? SUSPENDED
                : (OAUTH_ERRORS[callbackError ?? ""] ?? "That sign-in link is invalid or has expired. Please sign in again."))}
          </AlertDescription>
        </Alert>
      )}
      {unverified && <ResendVerification email={unverified} next={safeNextPath(searchParams.get("next"))} />}

      <GoogleButton type={tab} mode="signin" next={searchParams.get("next")} lastMethod={lastMethod} />
      <OrDivider label={<span className="flex items-center gap-1.5">or sign in with email {lastMethod === "password" && <PreviouslyUsed />}</span>} />

      <div className="grid gap-2">
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="email" required className="h-10" />
      </div>

      <div className="grid gap-2">
        <div className="flex items-center justify-between">
          <Label htmlFor="password">Password</Label>
          <Link href="/forgot-password" className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
            Forgot password?
          </Link>
        </div>
        <Input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className="h-10"
        />
      </div>

      <Button type="submit" size="lg" className="h-10" disabled={pending}>
        {pending ? "Signing in…" : tab === "admin" ? "Sign in as Admin" : "Sign in"}
      </Button>

      <p className="text-center text-sm text-muted-foreground">
        New here?{" "}
        <Link href={registerHref} className="font-medium text-foreground underline-offset-4 hover:underline">
          {tab === "admin" ? "Create an admin account" : "Create an account"}
        </Link>
      </p>
    </form>
  );
}
