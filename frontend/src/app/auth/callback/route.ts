import type { EmailOtpType } from "@supabase/supabase-js";
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import {
  CONTEXT_COOKIE,
  decodeContext,
  INTENT_COOKIE,
  LAST_METHOD_COOKIE,
  LAST_METHOD_MAX_AGE,
  oauthDestination,
  oauthErrorCode,
  RESET_PATH,
  sessionMethods,
} from "@/features/auth/oauth";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { env } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const EMAIL_OTP_TYPES = new Set<EmailOtpType>(["signup", "email", "recovery", "invite", "magiclink", "email_change"]);

/**
 * Landing point for every Supabase redirect (also served at /auth/confirm):
 *  - Email links: signup confirmation and password recovery, both styles
 *    (PKCE `?code=` from {{ .ConfirmationURL }}, and `?token_hash=&type=` templates).
 *    Email links always carry `?next=` (the app adds it to emailRedirectTo / redirectTo).
 *  - Google OAuth (PKCE `?code=`, no `next`): the account type is settled by FastAPI from the
 *    signed intent cookie; the destination comes from the TRUSTED role.
 * Supabase tokens are single-use and expire; a reused or expired link fails here. Tokens are never logged.
 */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const store = await cookies();
  const ctx = decodeContext(store.get(CONTEXT_COOKIE)?.value);
  const intent = store.get(INTENT_COOKIE)?.value;
  const to = (path: string) => NextResponse.redirect(new URL(path, origin));

  const code = searchParams.get("code");
  const tokenHash = searchParams.get("token_hash");
  const otpType = searchParams.get("type") as EmailOtpType | null;
  const providerError = searchParams.get("error");
  const description = searchParams.get("error_description");
  const hasNext = searchParams.has("next");
  const next = safeNextPath(searchParams.get("next"));
  const isRecovery = otpType === "recovery" || next === RESET_PATH;
  const isEmailLink = hasNext || Boolean(tokenHash) || !ctx;

  const supabase = await createSupabaseServerClient();

  // ---------------------------------------------------------------- email links
  if (isEmailLink) {
    const linkFailed = () => {
      if (/banned/i.test(description ?? "")) return to("/login?error=suspended");
      return to(isRecovery ? "/forgot-password?error=link_invalid" : "/login?error=link_invalid");
    };
    if (providerError) return linkFailed();

    let ok = false;
    if (tokenHash && otpType && EMAIL_OTP_TYPES.has(otpType)) {
      ok = !(await supabase.auth.verifyOtp({ type: otpType, token_hash: tokenHash })).error;
    } else if (code) {
      ok = !(await supabase.auth.exchangeCodeForSession(code)).error;
    }
    if (!ok) return linkFailed();
    const { data } = await supabase.auth.getSession();
    if (sessionMethods(data.session?.access_token ?? "").includes("oauth")) {
      // A Google return whose flow cookies expired: the account type cannot be settled safely.
      await supabase.auth.signOut({ scope: "local" });
      return to("/login?error=oauth_expired");
    }
    if (isRecovery) return to(RESET_PATH);

    // Email verified: send the account to its role's home (role read from FastAPI, never from the link).
    try {
      const r = await fetch(`${env.apiUrl}/me/home`, {
        headers: { Authorization: `Bearer ${data.session?.access_token ?? ""}` },
        cache: "no-store",
      });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) {
        await supabase.auth.signOut({ scope: "local" });
        const err = body?.error?.code === "account_suspended" ? "suspended" : "link_invalid";
        return to(`/login?error=${err}`);
      }
      const home: string = body.home;
      // A User may return to the page they started from; Admin and Owner go to their dashboards.
      return to(body.role === "bidder" && hasNext ? next : home);
    } catch {
      return to(next);
    }
  }

  // ---------------------------------------------------------------- Google OAuth
  const clearFlow = () => {
    store.delete({ name: INTENT_COOKIE, path: "/auth" });
    store.delete({ name: CONTEXT_COOKIE, path: "/auth" });
  };
  const fail = (err: string) => {
    clearFlow();
    if (ctx?.mode === "reauth" && err === "oauth_cancelled") return to("/account?error=oauth_cancelled");
    const page = ctx?.mode === "register" ? "register" : "login";
    return to(`/${page}?error=${err}${ctx && ctx.mode !== "reauth" ? `&type=${ctx.type}` : ""}`);
  };

  if (providerError) return fail(oauthErrorCode({ providerError, description }));
  if (!code) return fail("oauth_failed");

  const { data, error } = await supabase.auth.exchangeCodeForSession(code);
  if (error || !data.session) return fail(oauthErrorCode({ description: error?.message }));
  if (!sessionMethods(data.session.access_token).includes("oauth")) {
    clearFlow();
    return to(next);
  }

  // Without a valid intent the account type cannot be settled safely: end the session.
  let outcome: { role: "bidder" | "admin" | "owner" } | { error: string };
  if (!intent) {
    outcome = { error: "oauth_expired" };
  } else {
    try {
      const r = await fetch(`${env.apiUrl}/auth/oauth/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${data.session.access_token}` },
        body: JSON.stringify({ intent }),
        cache: "no-store",
      });
      const body = await r.json().catch(() => ({}));
      outcome = r.ok ? { role: body.role } : { error: oauthErrorCode({ apiCode: body?.error?.code }) };
    } catch {
      outcome = { error: "oauth_unavailable" };
    }
  }

  if ("error" in outcome) {
    // Revoke only this new session (other devices stay signed in) and clear the auth cookies.
    await supabase.auth.signOut({ scope: "local" });
    return fail(outcome.error);
  }

  clearFlow();
  store.set(LAST_METHOD_COOKIE, "google", {
    path: "/", sameSite: "lax", maxAge: LAST_METHOD_MAX_AGE, secure: origin.startsWith("https://"),
  });
  if (ctx?.mode === "reauth") return to(ctx.next);
  return to(oauthDestination(outcome.role, ctx?.next ?? "/marketplace"));
}
