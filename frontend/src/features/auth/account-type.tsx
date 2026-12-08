"use client";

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
export function AccountTypeTabs({ value, onChange, mode = "register" }: {
  value: AccountType; onChange: (v: AccountType) => void; mode?: "signin" | "register";
}) {
  // Figma 04 "Auth / Role selector". The choice is a request: permissions are checked server-side.
  const options = [
    { v: "user" as const, label: "User", hint: "Browse & bid" },
    { v: "admin" as const, label: "Admin", hint: "Manage auctions" },
  ];
  const signin = mode === "signin";
  return (
    <div className="grid gap-2">
      {/* Sign-in keeps the group's accessible name but shows no caption. */}
      {!signin && <p id="account-type-label" className="text-sm">Choose how you’ll use AURELOT</p>}
      <div role="radiogroup" aria-labelledby={signin ? undefined : "account-type-label"} aria-label={signin ? "Account type" : undefined}
           className="grid grid-cols-2 gap-2">
        {options.map(({ v, label, hint }) => (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={value === v}
            onClick={() => onChange(v)}
            className={cn(
              "grid min-h-[56px] content-center gap-0.5 px-3.5 py-2 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-oxblood",
              value === v ? "bg-carbon text-white" : "border border-plinth bg-stone hover:bg-plinth",
            )}
          >
            <span className="text-[15px] font-medium leading-tight">{label}{value === v && <span className="ml-2 text-[13px]">✓ Selected</span>}</span>
            <span className={cn("text-[13px] leading-tight", value === v ? "text-white/80" : "text-muted-foreground")}>{hint}</span>
          </button>
        ))}
      </div>
      {/* Sign-in shows no helper text under the cards (the role is still verified server-side). */}
      {!signin && (value === "admin" ? (
        <p className="text-[13px] text-carbon/80">Admin selection does not grant access. Your account permissions are checked.</p>
      ) : (
        <p className="text-sm text-carbon/80">You can browse public auctions without an account.</p>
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
  if (selected === "admin" && role !== "admin") return "This account does not have Admin access. This is a User account: choose User, or use an authorised Admin account.";
  if (selected === "user" && role === "admin") return "This is an Admin account. Choose Admin to sign in.";
  return null;
}

/** Where to go after sign-in, decided by the TRUSTED role from FastAPI (never by the chosen tab). */
export async function destinationFor(next: string, explicitNext: boolean): Promise<{ path: string; role: UserProfile["role"] }> {
  const me = await authedApi<UserProfile>("/me");
  if (explicitNext && next !== "/marketplace") return { path: next, role: me.role };
  const home = me.role === "owner" ? "/owner" : me.role === "admin" ? "/admin" : next;
  return { path: home, role: me.role };
}
