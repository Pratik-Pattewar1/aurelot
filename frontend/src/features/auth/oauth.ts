/**
 * Google sign-in helpers shared by the route handlers and the auth screens.
 * Pure functions only (no Next.js or browser APIs), so they are unit-tested.
 */
import { safeNextPath } from "@/features/auth/safe-next-path";

export type OAuthMode = "signin" | "register" | "reauth";
export type OAuthAccountType = "user" | "admin";

/** HttpOnly cookie holding the backend-signed account-type intent (opaque to the browser). */
export const INTENT_COOKIE = "sbn_oauth_intent";
/** HttpOnly cookie: which screen started the flow and the safe return path (no authority). */
export const CONTEXT_COOKIE = "sbn_oauth_ctx";
/** Readable cookie: the sign-in METHOD last used on this device ("google" | "password"); never an email. */
export const LAST_METHOD_COOKIE = "sbn_last_method";
export const LAST_METHOD_MAX_AGE = 60 * 60 * 24 * 180;

export interface OAuthContext {
  mode: OAuthMode;
  type: OAuthAccountType;
  next: string;
}

export function parseStartParams(params: URLSearchParams): OAuthContext | null {
  const mode = params.get("mode");
  // Re-authentication keeps the account's own role: the type is irrelevant there.
  const type = mode === "reauth" ? "user" : params.get("type");
  if ((type !== "user" && type !== "admin") || (mode !== "signin" && mode !== "register" && mode !== "reauth")) return null;
  return { type, mode, next: safeNextPath(params.get("next")) };
}

export function encodeContext(ctx: OAuthContext): string {
  return encodeURIComponent(JSON.stringify(ctx));
}

/** Cookie content is re-validated: a tampered cookie can only fall back to safe defaults. */
export function decodeContext(raw: string | undefined): OAuthContext | null {
  if (!raw) return null;
  try {
    const v = JSON.parse(decodeURIComponent(raw));
    return parseStartParams(new URLSearchParams({ type: v?.type ?? "", mode: v?.mode ?? "", next: v?.next ?? "" }));
  } catch {
    return null;
  }
}

/** Home for the TRUSTED role reported by FastAPI. Users may return to a safe in-app page. */
export function oauthDestination(role: "bidder" | "admin" | "owner", next: string): string {
  if (role === "owner") return "/owner";
  if (role === "admin") return "/admin";
  return safeNextPath(next);
}

/** Map backend / Supabase failures to the error codes the auth screens understand. */
export function oauthErrorCode(input: { apiCode?: string; providerError?: string | null; description?: string | null }): string {
  const { apiCode, providerError, description } = input;
  if (apiCode === "role_mismatch_user" || apiCode === "role_mismatch_admin" || apiCode === "reauth_wrong_account") return apiCode;
  if (apiCode === "account_suspended" || /banned/i.test(description ?? "")) return "suspended";
  if (apiCode === "oauth_intent_expired") return "oauth_expired";
  if (apiCode === "oauth_not_configured") return "oauth_unavailable";
  if (providerError === "access_denied") return "oauth_cancelled";
  return "oauth_failed";
}

export const OAUTH_ERRORS: Record<string, string> = {
  role_mismatch_user: "This Google account is a User account. Choose “User” and continue with Google again.",
  role_mismatch_admin: "This Google account is an Admin account. Choose “Admin” and continue with Google again.",
  oauth_cancelled: "Google sign-in was cancelled. You can try again or use your email and password.",
  oauth_expired: "The Google sign-in took too long and expired. Please try again.",
  oauth_unavailable: "Google sign-in is temporarily unavailable. Please use your email and password.",
  oauth_failed: "Google sign-in could not be completed. Please try again.",
  reauth_wrong_account: "That was a different Google account, so you have been signed out. Sign in again with the account you want to delete.",
  link_invalid: "That link is invalid, expired or has already been used. If you already verified your email, simply sign in.",
  account_deleted: "This account has been deleted.",
  email_not_confirmed: "Please verify your email address first. Check your inbox for the verification link.",
  suspended: "This account has been suspended by the platform owner. Contact support if you think this is a mistake.",
};

/** The access token's `amr` claim says how the session was created (routing only; FastAPI verifies tokens). */
export function sessionMethods(accessToken: string): string[] {
  try {
    const part = (accessToken.split(".")[1] ?? "").replace(/-/g, "+").replace(/_/g, "/");
    const json = JSON.parse(atob(part + "=".repeat((4 - (part.length % 4)) % 4)));
    return Array.isArray(json?.amr) ? json.amr.map((a: { method?: string }) => String(a?.method ?? "")) : [];
  } catch {
    return [];
  }
}

/** Where password-recovery links land after the callback. */
export const RESET_PATH = "/reset-password";

/** `amr` entries with their timestamps (seconds). Routing/UX only; FastAPI and Supabase enforce. */
export function sessionAmr(accessToken: string): { method: string; timestamp: number }[] {
  try {
    const part = (accessToken.split(".")[1] ?? "").replace(/-/g, "+").replace(/_/g, "/");
    const json = JSON.parse(atob(part + "=".repeat((4 - (part.length % 4)) % 4)));
    return Array.isArray(json?.amr)
      ? json.amr.map((a: { method?: string; timestamp?: number }) => ({ method: String(a?.method ?? ""), timestamp: Number(a?.timestamp ?? 0) }))
      : [];
  } catch {
    return [];
  }
}

/** A session created from a password-recovery link (PKCE code or token-hash) within `maxAgeSeconds`. */
export function isRecentRecovery(accessToken: string, nowSeconds: number, maxAgeSeconds = 900): boolean {
  return sessionAmr(accessToken).some((a) => (a.method === "recovery" || a.method === "otp") && nowSeconds - a.timestamp <= maxAgeSeconds);
}
