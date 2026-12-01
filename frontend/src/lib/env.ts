/**
 * Public (browser-safe) configuration.
 *
 * Only NEXT_PUBLIC_* values belong here, and they are visible to anyone.
 * NEVER add the Supabase secret/service-role key, database password or any
 * AI provider key to the frontend.
 *
 * Next.js inlines NEXT_PUBLIC_* at build time only when referenced literally,
 * hence the explicit property accesses below.
 */
function required(name: string, value: string | undefined): string {
  if (!value) {
    throw new Error(
      `Missing environment variable ${name}. Copy frontend/.env.example to frontend/.env.local and fill it in.`,
    );
  }
  return value;
}

export const env = {
  supabaseUrl: required("NEXT_PUBLIC_SUPABASE_URL", process.env.NEXT_PUBLIC_SUPABASE_URL),
  supabasePublishableKey: required(
    "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
  ),
  apiUrl: required("NEXT_PUBLIC_API_URL", process.env.NEXT_PUBLIC_API_URL).replace(/\/$/, ""),
} as const;
