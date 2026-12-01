import "server-only";

import { apiFetch, ApiError } from "@/lib/api/client";
import type { UserProfile } from "@/lib/api/types";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * Server-side: ask FastAPI who the current user is.
 * getClaims() verifies the JWT locally first; FastAPI then verifies it again
 * and returns the authoritative role from the profiles table.
 */
export async function getServerMe(): Promise<UserProfile | null> {
  const supabase = await createSupabaseServerClient();
  const { data: claims } = await supabase.auth.getClaims();
  if (!claims?.claims?.sub) return null;

  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return null;

  try {
    return await apiFetch<UserProfile>("/me", { token });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}
