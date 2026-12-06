import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { CONTEXT_COOKIE, encodeContext, INTENT_COOKIE, parseStartParams } from "@/features/auth/oauth";
import { env } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * GET /auth/oauth/start?type=user|admin&mode=signin|register[&next=/path]
 *
 * 1. Asks FastAPI for a signed, short-lived account-type intent and keeps it in an HttpOnly
 *    cookie (the role choice never travels back through an editable URL parameter).
 * 2. Starts Supabase's Google OAuth with PKCE on the server (the code verifier is stored in
 *    Supabase's own cookie) and redirects the browser to Google.
 */
export async function GET(request: NextRequest) {
  const { origin } = request.nextUrl;
  const ctx = parseStartParams(request.nextUrl.searchParams);
  if (!ctx) return NextResponse.redirect(new URL("/login", origin));
  const back = (code: string) =>
    NextResponse.redirect(new URL(
      ctx.mode === "reauth" ? `/account?error=${code}` : `/${ctx.mode === "register" ? "register" : "login"}?error=${code}&type=${ctx.type}`,
      origin));

  const supabase = await createSupabaseServerClient();
  // Re-authentication (before deleting an account) is bound to the signed-in account.
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  let loginHint: string | undefined;
  if (ctx.mode === "reauth") {
    const { data: claims } = await supabase.auth.getClaims();
    const { data: s } = await supabase.auth.getSession();
    if (!claims?.claims?.sub || !s.session) return NextResponse.redirect(new URL("/login?next=/account", origin));
    headers.Authorization = `Bearer ${s.session.access_token}`;
    loginHint = typeof claims.claims.email === "string" ? claims.claims.email : undefined;
  }

  let intent: { intent: string; max_age: number };
  try {
    const r = await fetch(`${env.apiUrl}/auth/oauth/intent`, {
      method: "POST",
      headers,
      body: JSON.stringify({ account_type: ctx.type, mode: ctx.mode }),
      cache: "no-store",
    });
    if (!r.ok) return back("oauth_unavailable");
    intent = await r.json();
  } catch {
    return back("oauth_unavailable");
  }

  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: `${origin}/auth/callback`,
      skipBrowserRedirect: true,
      // Re-authentication asks Google to confirm the account again (max_age=0 → fresh sign-in).
      queryParams: ctx.mode === "reauth"
        ? { prompt: "select_account", max_age: "0", ...(loginHint ? { login_hint: loginHint } : {}) }
        : { prompt: "select_account" },
    },
  });
  if (error || !data?.url) return back("oauth_unavailable");

  const store = await cookies();
  const common = {
    httpOnly: true,
    sameSite: "lax" as const, // sent on the top-level redirect back from Google
    secure: origin.startsWith("https://"),
    path: "/auth",
    maxAge: intent.max_age,
  };
  store.set(INTENT_COOKIE, intent.intent, common);
  store.set(CONTEXT_COOKIE, encodeContext(ctx), common);
  return NextResponse.redirect(data.url);
}
