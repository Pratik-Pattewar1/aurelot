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
    NextResponse.redirect(new URL(`/${ctx.mode === "register" ? "register" : "login"}?error=${code}&type=${ctx.type}`, origin));

  let intent: { intent: string; max_age: number };
  try {
    const r = await fetch(`${env.apiUrl}/auth/oauth/intent`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ account_type: ctx.type, mode: ctx.mode }),
      cache: "no-store",
    });
    if (!r.ok) return back("oauth_unavailable");
    intent = await r.json();
  } catch {
    return back("oauth_unavailable");
  }

  const supabase = await createSupabaseServerClient();
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: `${origin}/auth/callback`,
      skipBrowserRedirect: true,
      queryParams: { prompt: "select_account" },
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
