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
  sessionMethods,
} from "@/features/auth/oauth";
import { safeNextPath } from "@/features/auth/safe-next-path";
import { env } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * Landing point for Supabase redirects:
 *  - Google OAuth (PKCE `?code=`): exchange the code, then let FastAPI settle/check the account
 *    type from the signed intent cookie. The destination comes from the TRUSTED role.
 *  - Email links (signup confirmation, etc.): `?code=` or `?token_hash=&type=`.
 * Tokens are never logged.
 */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const store = await cookies();
  const ctx = decodeContext(store.get(CONTEXT_COOKIE)?.value);
  const intent = store.get(INTENT_COOKIE)?.value;
  const clearFlow = () => {
    store.delete({ name: INTENT_COOKIE, path: "/auth" });
    store.delete({ name: CONTEXT_COOKIE, path: "/auth" });
  };
  const fail = (code: string) => {
    clearFlow();
    const page = ctx?.mode === "register" ? "register" : "login";
    return NextResponse.redirect(new URL(`/${page}?error=${code}${ctx ? `&type=${ctx.type}` : ""}`, origin));
  };

  const code = searchParams.get("code");
  const tokenHash = searchParams.get("token_hash");
  const type = searchParams.get("type") as EmailOtpType | null;
  const providerError = searchParams.get("error");

  // Cancelled at Google, or refused by Supabase (e.g. a suspended account).
  if (providerError) {
    return fail(oauthErrorCode({ providerError, description: searchParams.get("error_description") }));
  }

  const supabase = await createSupabaseServerClient();

  if (tokenHash && type) {
    const ok = !(await supabase.auth.verifyOtp({ type, token_hash: tokenHash })).error;
    return NextResponse.redirect(new URL(ok ? safeNextPath(searchParams.get("next")) : "/login?error=link_invalid", origin));
  }
  if (!code) return ctx ? fail("oauth_failed") : NextResponse.redirect(new URL("/login?error=link_invalid", origin));

  const { data, error } = await supabase.auth.exchangeCodeForSession(code);
  if (error || !data.session) {
    // Expired / reused code or missing PKCE verifier (e.g. opened in another browser).
    return ctx ? fail(oauthErrorCode({ description: error?.message })) : NextResponse.redirect(new URL("/login?error=link_invalid", origin));
  }

  const isOAuth = sessionMethods(data.session.access_token).includes("oauth");
  if (!isOAuth) {
    // Email confirmation link: unchanged behaviour.
    return NextResponse.redirect(new URL(safeNextPath(searchParams.get("next")), origin));
  }

  // Google sign-in. Without a valid intent the account type cannot be settled safely: end the session.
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
  return NextResponse.redirect(new URL(oauthDestination(outcome.role, ctx?.next ?? "/marketplace"), origin));
}
