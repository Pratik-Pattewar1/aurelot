import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import { safeNextPath } from "@/features/auth/safe-next-path";
import { env } from "@/lib/env";
import { isGuestOnly, requiresSignIn } from "@/lib/route-access";


/**
 * Runs before every matched request:
 *  1. Refreshes the Supabase session cookie when the access token is near expiry.
 *  2. Optimistic redirects (not authorization): signed-out users away from app
 *     pages, signed-in users away from login/register.
 * Real authorization happens in FastAPI on every API call.
 */
export async function updateSession(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabase = createServerClient(env.supabaseUrl, env.supabasePublishableKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet, headers) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) =>
          response.cookies.set(name, value, options),
        );
        Object.entries(headers ?? {}).forEach(([key, value]) => response.headers.set(key, value));
      },
    },
  });

  // getClaims() verifies the JWT signature (via JWKS for asymmetric keys).
  // Do not put code between client creation and this call.
  const { data } = await supabase.auth.getClaims();
  const signedIn = Boolean(data?.claims?.sub);
  const path = request.nextUrl.pathname;

  if (!signedIn && requiresSignIn(path)) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(path + request.nextUrl.search)}`;
    return copyCookies(response, NextResponse.redirect(url));
  }

  if (signedIn && isGuestOnly(path)) {
    // Already signed in: honour a safe internal return URL, else go to the marketplace.
    const url = new URL(safeNextPath(request.nextUrl.searchParams.get("next")), request.nextUrl.origin);
    return copyCookies(response, NextResponse.redirect(url));
  }

  return response;
}

/** Keep refreshed auth cookies when we swap the response for a redirect. */
function copyCookies(from: NextResponse, to: NextResponse) {
  from.cookies.getAll().forEach((cookie) => to.cookies.set(cookie));
  return to;
}
