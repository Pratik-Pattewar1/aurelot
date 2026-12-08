"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { AccountTypeTabs, destinationFor, type AccountType } from "@/features/auth/account-type";
import { AuthField, AuthHeading, AuthNotice, AuthSecondary, AuthSubmit, AuthTextLink, authInput, MethodDivider, PasswordInput } from "@/features/auth/components/auth-ui";
import { ResendVerification, verificationRedirect } from "@/features/auth/components/email-actions";
import { GoogleButton, rememberMethod, useLastMethod } from "@/features/auth/components/google-button";
import { OAUTH_ERRORS } from "@/features/auth/oauth";
import { type FieldErrors, MIN_PASSWORD, validate } from "@/features/auth/registration-validation";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { authedApi } from "@/lib/api/browser";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";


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
  const [fields, setFields] = useState<FieldErrors>({});

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const form = new FormData(event.currentTarget);
    const fullName = String(form.get("fullName") ?? "").trim();
    const email = String(form.get("email") ?? "").trim();
    const password = String(form.get("password") ?? "");

    const invalid = validate(fullName, email, password);
    setFields(invalid);
    if (Object.keys(invalid).length > 0) return setError("Please correct the fields below.");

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
      <div className="grid gap-7" role="status">
        <p className="text-sm">Continuing as <span className="ml-1 bg-carbon px-2 py-1 text-white">{type === "admin" ? "Admin" : "User"}</span></p>
        <AuthHeading title="Verify your email."
                     description="Your account has been created. Follow the verification link sent to your email to finish setting up your account." />
        <AuthNotice title="Email delivery">
          To <span className="font-medium text-carbon">{sentTo}</span>. Check your spam folder too. The link works once; opening it in
          this browser signs you in straight away.
        </AuthNotice>
        {type === "admin" && <p className="text-sm text-muted-foreground">Admin access remains subject to your account’s existing permissions.</p>}
        <ResendVerification email={sentTo} next={next} autoStart />
        <AuthSecondary href={`/login?next=${encodeURIComponent(next)}`}>Return to sign in</AuthSecondary>
        <button type="button" onClick={() => setSentTo(null)} className="w-fit text-[15px] text-oxblood underline-offset-4 hover:underline">
          Use a different email
        </button>
      </div>
    );
  }

  const err = (k: keyof FieldErrors) => fields[k] ?? null;
  return (
    <div className="grid gap-4" data-auth-dense>
      <AuthHeading title="Create account" />
      {/* Same order as Sign in: email registration first, Google below the divider. */}
      <form onSubmit={onSubmit} className="grid gap-3 [@media(max-height:820px)]:gap-2.5" noValidate>
        <AccountTypeTabs value={type} onChange={setType} mode="register" />
        {error && <AuthNotice tone="error">{error}</AuthNotice>}

        <AuthField id="fullName" label="Full name" required error={err("fullName")}>
          <input id="fullName" name="fullName" autoComplete="name" required maxLength={120} placeholder="Your full name"
                 aria-invalid={Boolean(err("fullName")) || undefined} aria-describedby={err("fullName") ? "fullName-error" : undefined} className={authInput} />
        </AuthField>

        <AuthField id="email" label="Email address" required error={err("email")}>
          <input id="email" name="email" type="email" autoComplete="email" required placeholder="you@example.com"
                 aria-invalid={Boolean(err("email")) || undefined} aria-describedby={err("email") ? "email-error" : undefined} className={authInput} />
        </AuthField>

        <AuthField id="password" label="Password" required error={err("password")}
                   hint={<>* Required fields. Use a unique password of at least {MIN_PASSWORD} characters.</>}>
          <PasswordInput id="password" name="password" autoComplete="new-password" minLength={MIN_PASSWORD}
                         invalid={Boolean(err("password"))} describedBy={err("password") ? "password-error" : "password-hint"} />
        </AuthField>

        <p className="text-[13px] leading-snug text-muted-foreground">
          By registering you accept our <Link href="/privacy" className="underline underline-offset-2">privacy notice</Link>,
          including how your sign-up IP address and approximate location are used.
        </p>

        <AuthSubmit pending={pending} pendingLabel="Creating account…">{type === "admin" ? "Create admin account" : "Create account"}</AuthSubmit>

        <MethodDivider label="Or continue with" />

        <GoogleButton type={type} mode="register" next={searchParams.get("next")} lastMethod={lastMethod} />

        <p className="text-center text-[15px] text-carbon/80">
          Already have an account? <AuthTextLink href={`/login?next=${encodeURIComponent(next)}`}>Sign in</AuthTextLink>
        </p>
      </form>
    </div>
  );
}
