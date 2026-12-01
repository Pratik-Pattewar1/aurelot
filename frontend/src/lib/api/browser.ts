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
