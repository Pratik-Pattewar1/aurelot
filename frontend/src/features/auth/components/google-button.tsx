"use client";

import { useSyncExternalStore } from "react";

import { LAST_METHOD_COOKIE, LAST_METHOD_MAX_AGE, type OAuthMode } from "@/features/auth/oauth";
import type { AccountType } from "@/features/auth/account-type";
import { cn } from "@/lib/utils";

export type SignInMethod = "google" | "password";

const noop = () => () => undefined;
function readLastMethod(): SignInMethod | null {
  const m = document.cookie.match(new RegExp(`(?:^|; )${LAST_METHOD_COOKIE}=(google|password)(?:;|$)`));
  return (m?.[1] as SignInMethod | undefined) ?? null;
}

/**
 * The sign-in method last used on THIS device (a method, never an email or account).
 * Null on the server and until hydration, so the label never flashes or mismatches.
 */
export function useLastMethod(): SignInMethod | null {
  return useSyncExternalStore(noop, readLastMethod, () => null);
}

export function rememberMethod(method: SignInMethod) {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${LAST_METHOD_COOKIE}=${method}; Path=/; Max-Age=${LAST_METHOD_MAX_AGE}; SameSite=Lax${secure}`;
}

export function PreviouslyUsed({ className }: { className?: string }) {
  return (
    <span className={cn("rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground", className)}>
      Previously used
    </span>
  );
}

function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-[18px]" aria-hidden>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

/**
 * "Continue with Google". A plain navigation to the server route that issues the signed
 * account-type intent and starts PKCE OAuth; the selected type is a request the backend validates.
 */
export function GoogleButton({ type, mode, next, lastMethod }: {
  type: AccountType; mode: OAuthMode; next: string | null; lastMethod: SignInMethod | null;
}) {
  const params = new URLSearchParams({ type, mode });
  if (next) params.set("next", next);
  return (
    <a
      href={`/auth/oauth/start?${params}`}
      data-testid="google-signin"
      className="relative flex h-10 items-center justify-center gap-2.5 rounded-lg border bg-background px-3 text-sm font-medium transition-colors hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <GoogleMark />
      Continue with Google
      <span className="absolute right-2 top-1/2 -translate-y-1/2">
        {lastMethod === "google" ? (
          <PreviouslyUsed />
        ) : (
          <span className="rounded-full bg-brass/15 px-1.5 py-0.5 text-[10px] font-medium text-foreground">Recommended</span>
        )}
      </span>
    </a>
  );
}

export function OrDivider({ label }: { label: React.ReactNode }) {
  return (
    <div className="flex items-center gap-3 text-xs text-muted-foreground">
      <span className="h-px flex-1 bg-border" />
      {label}
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}
