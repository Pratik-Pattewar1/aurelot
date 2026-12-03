"use client";

import { Gavel, ShieldCheck } from "lucide-react";

import { authedApi } from "@/lib/api/browser";
import type { UserProfile } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export type AccountType = "user" | "admin";

/**
 * "Continue as User / Continue as Admin". On REGISTRATION it selects the account
 * type to create (the database trigger decides the role: only bidder or admin, never
 * owner). On SIGN-IN it is cosmetic: the destination always comes from the role that
 * FastAPI reports for the account.
 */
export function AccountTypeTabs({ value, onChange, mode }: {
  value: AccountType; onChange: (v: AccountType) => void; mode: "signin" | "register";
}) {
  const verb = mode === "signin" ? "Sign in as" : "Create account as";
  const options = [
    { v: "user" as const, label: `${verb} User`, hint: "Browse and place sealed bids", icon: Gavel },
    { v: "admin" as const, label: `${verb} Admin`, hint: "Create and run your own auctions", icon: ShieldCheck },
  ];
  return (
    <div role="radiogroup" aria-label="Account type" className="grid grid-cols-2 gap-2">
      {options.map(({ v, label, hint, icon: Icon }) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={cn(
            "grid gap-0.5 rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            value === v ? "border-primary bg-primary/5" : "hover:bg-muted/60",
          )}
        >
          <span className="flex items-center gap-1.5 text-sm font-medium"><Icon className="size-4 text-brass" aria-hidden /> {label}</span>
          <span className="text-xs text-muted-foreground">{hint}</span>
        </button>
      ))}
    </div>
  );
}

/**
 * Does the account's TRUSTED role (from FastAPI) match the sign-in option the person chose?
 * Returns an error message when it does not. The Owner may use either option.
 */
export function roleMismatch(selected: AccountType, role: UserProfile["role"]): string | null {
  if (role === "owner") return null;
  if (selected === "admin" && role !== "admin") return "This is a User account. Choose “Sign in as User”.";
  if (selected === "user" && role === "admin") return "This is an Admin account. Choose “Sign in as Admin”.";
  return null;
}

/** Where to go after sign-in, decided by the TRUSTED role from FastAPI (never by the chosen tab). */
export async function destinationFor(next: string, explicitNext: boolean): Promise<{ path: string; role: UserProfile["role"] }> {
  const me = await authedApi<UserProfile>("/me");
  if (explicitNext && next !== "/marketplace") return { path: next, role: me.role };
  const home = me.role === "owner" ? "/owner" : me.role === "admin" ? "/admin" : next;
  return { path: home, role: me.role };
}
