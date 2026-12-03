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
export function AccountTypeTabs({ value, onChange }: { value: AccountType; onChange: (v: AccountType) => void }) {
  const options = [
    { v: "user" as const, label: "Continue as User", hint: "Browse and place sealed bids", icon: Gavel },
    { v: "admin" as const, label: "Continue as Admin", hint: "Create and run your own auctions", icon: ShieldCheck },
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

/** Where to go after sign-in, decided by the TRUSTED role from FastAPI (never by the chosen tab). */
export async function destinationFor(next: string, explicitNext: boolean): Promise<{ path: string; role: UserProfile["role"] }> {
  const me = await authedApi<UserProfile>("/me");
  if (explicitNext && next !== "/marketplace") return { path: next, role: me.role };
  const home = me.role === "owner" ? "/owner" : me.role === "admin" ? "/admin" : next;
  return { path: home, role: me.role };
}
