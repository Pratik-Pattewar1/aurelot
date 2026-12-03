"use client";

import { apiFetch, ApiError } from "@/lib/api/client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

/**
 * Authenticated API call from the browser. Reads the current Supabase session
 * (supabase-js refreshes it automatically) and forwards its access token to
 * FastAPI, which verifies it independently.
 */
export async function authedApi<T>(path: string, init?: Parameters<typeof apiFetch>[1]): Promise<T> {
  const supabase = getSupabaseBrowserClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) {
    throw new ApiError(401, "unauthenticated", "Your session has ended. Please sign in again.");
  }
  return apiFetch<T>(path, { ...init, token });
}

/** Public endpoint call: attaches the access token when signed in, works without one. */
export async function optionalAuthApi<T>(path: string, init?: Parameters<typeof apiFetch>[1]): Promise<T> {
  const { data } = await getSupabaseBrowserClient().auth.getSession();
  return apiFetch<T>(path, { ...init, token: data.session?.access_token ?? null });
}

/** True when the browser holds a Supabase session (not a proof of identity; FastAPI verifies). */
export async function hasSession(): Promise<boolean> {
  const { data } = await getSupabaseBrowserClient().auth.getSession();
  return Boolean(data.session);
}
