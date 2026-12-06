"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AccountTypeTabs, destinationFor, type AccountType } from "@/features/auth/account-type";
import { ResendVerification, verificationRedirect } from "@/features/auth/components/email-actions";
import { GoogleButton, OrDivider, rememberMethod, useLastMethod } from "@/features/auth/components/google-button";
import { OAUTH_ERRORS } from "@/features/auth/oauth";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { authedApi } from "@/lib/api/browser";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

const MIN_PASSWORD = 8;

export function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = safeNextPath(searchParams.get("next"));
  const callbackError = searchParams.get("error");
  const [error, setError] = useState<string | null>(callbackError ? (OAUTH_ERRORS[callbackError] ?? OAUTH_ERRORS.oauth_failed) : null);
  const lastMethod = useLastMethod();
  const [pending, setPending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [type, setType] = useState<AccountType>(searchParams.get("type") === "admin" ? "admin" : "user");

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const form = new FormData(event.currentTarget);
    const fullName = String(form.get("fullName") ?? "").trim();
    const email = String(form.get("email") ?? "").trim();
    const password = String(form.get("password") ?? "");

    if (fullName.length < 2) return setError("Please enter your full name.");
    if (password.length < MIN_PASSWORD)
      return setError(`Password must be at least ${MIN_PASSWORD} characters.`);

    setPending(true);
    const { data, error: signUpError } = await getSupabaseBrowserClient().auth.signUp({
      email,
      password,
      options: {
        // account_type is a REQUEST: the database trigger maps it to bidder or admin only
        // (never owner). Any other metadata (e.g. "role") is ignored.
        data: { full_name: fullName, account_type: type === "admin" ? "admin" : "user" },
        emailRedirectTo: verificationRedirect(next),
      },
    });
    setPending(false);

    if (signUpError) {
      // Never echo provider details that could reveal whether an address is registered.
      setError(
        signUpError.code === "weak_password" ? "That password is too weak. Use a longer password with mixed characters."
          : signUpError.code === "over_email_send_rate_limit" || signUpError.status === 429
            ? "Too many sign-up emails were requested. Please wait a few minutes and try again."
            : signUpError.code === "validation_failed" || signUpError.code === "email_address_invalid"
              ? "Please enter a valid email address."
              : "The account could not be created. Please try again.",
      );
      return;
    }

    if (data.session) {
      // Email confirmation is disabled in this Supabase project: signed in immediately.
      // Record the sign-up IP observed by the backend (Owner-only; see the privacy notice).
      await authedApi("/me/registration-context", { method: "POST" }).catch(() => undefined);
      rememberMethod("password");
      const { path } = await destinationFor(next, searchParams.has("next")).catch(() => ({ path: next }));
      router.replace(path);
      router.refresh();
    } else {
      setSentTo(email);
    }
  }

  if (sentTo) {
    return (
      <div className="grid gap-4 text-center" role="status">
        <MailCheck className="mx-auto size-10 text-brass" aria-hidden />
        <h2 className="font-heading text-2xl">Check your inbox</h2>
        <p className="text-sm text-muted-foreground">
          We sent a verification link to <span className="font-medium text-foreground">{sentTo}</span>.
          Open it to activate your {type === "admin" ? "Admin" : "User"} account. You cannot sign in until the email is verified.
        </p>
        <p className="text-xs text-muted-foreground">
          The link works once. Opening it in this browser signs you in straight away; from another device, verify and then sign in.
        </p>
        <ResendVerification email={sentTo} next={next} autoStart />
        <Link href={`/login?next=${encodeURIComponent(next)}`} className="text-sm font-medium underline-offset-4 hover:underline">
          Back to sign in
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-5">
      <AccountTypeTabs value={type} onChange={setType} mode="register" />
      <p className="-mt-2 text-xs text-muted-foreground">
        {type === "admin"
          ? "Admins create and manage their own auctions. Admin accounts cannot place bids."
          : "Users browse the marketplace and place sealed bids."}
      </p>
      {error && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <GoogleButton type={type} mode="register" next={searchParams.get("next")} lastMethod={lastMethod} />
      <OrDivider label="or register with email" />

      <div className="grid gap-2">
        <Label htmlFor="fullName">Full name</Label>
        <Input id="fullName" name="fullName" autoComplete="name" required maxLength={120} className="h-10" />
      </div>

      <div className="grid gap-2">
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="email" required className="h-10" />
      </div>

      <div className="grid gap-2">
        <Label htmlFor="password">Password</Label>
        <Input
          id="password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          aria-describedby="password-hint"
          className="h-10"
        />
        <p id="password-hint" className="text-xs text-muted-foreground">
          At least {MIN_PASSWORD} characters.
        </p>
      </div>

      <Button type="submit" size="lg" className="h-10" disabled={pending}>
        {pending ? "Creating account…" : type === "admin" ? "Create admin account" : "Create account"}
      </Button>

      <p className="text-center text-xs text-muted-foreground">
        By registering you accept our <Link href="/privacy" className="underline underline-offset-2">privacy notice</Link>,
        including how your sign-up IP address and approximate location are used.
      </p>

      <p className="text-center text-sm text-muted-foreground">
        Already registered?{" "}
        <Link href={`/login?next=${encodeURIComponent(next)}`} className="font-medium text-foreground underline-offset-4 hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}
