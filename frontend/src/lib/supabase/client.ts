"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

import { env } from "@/lib/env";

let browserClient: SupabaseClient | undefined;

/**
 * Browser Supabase client. Used ONLY for: auth (sign-in/up/out, session),
 * and later Realtime subscriptions. All business data goes through FastAPI.
 */
export function getSupabaseBrowserClient(): SupabaseClient {
  browserClient ??= createBrowserClient(env.supabaseUrl, env.supabasePublishableKey);
  return browserClient;
}
