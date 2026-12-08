"use client";

import { AlertCircle, ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { cn } from "@/lib/utils";

/*
 * Figma 04 "Auth / Field", "Auth / Google action" and primary action. Shared by every
 * authentication screen so labels, errors and focus states are identical everywhere.
 */
export const authInput =
  "h-11 w-full min-w-0 rounded-none border border-carbon/35 bg-paper px-3.5 text-base outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-carbon focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-oxblood aria-invalid:border-destructive aria-invalid:outline-destructive";

export function AuthHeading({ title, description }: { title: string; description?: React.ReactNode }) {
  return (
    <div className="grid gap-2">
      <h1 className="font-heading text-[38px] leading-[1.05] tracking-tight sm:text-[42px]">{title}</h1>
      {description && <p className="text-base leading-relaxed text-carbon/85">{description}</p>}
    </div>
  );
}

export function AuthField({ id, label, required, error, hint, children }: {
  id: string; label: string; required?: boolean; error?: string | null; hint?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-sm">
        {label}{required && <span aria-hidden> *</span>}
      </label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="flex items-center gap-1.5 text-sm text-destructive"><AlertCircle className="size-4 shrink-0" aria-hidden />{error}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

/** Password input with a Show / Hide toggle (Figma "Show"). */
export function PasswordInput({ id, name, autoComplete, invalid, describedBy, minLength }: {
  id: string; name: string; autoComplete: string; invalid?: boolean; describedBy?: string; minLength?: number;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <input id={id} name={name} type={shown ? "text" : "password"} autoComplete={autoComplete} required minLength={minLength}
             aria-invalid={invalid || undefined} aria-describedby={describedBy} className={cn(authInput, "pr-20")} />
      <button type="button" onClick={() => setShown((s) => !s)} aria-controls={id} aria-pressed={shown}
              aria-label={shown ? "Hide password" : "Show password"}
              className="absolute right-1.5 top-1/2 h-8 -translate-y-1/2 rounded-sm px-3 text-sm hover:bg-stone focus-visible:outline-2 focus-visible:outline-oxblood">
        {shown ? "Hide" : "Show"}
      </button>
    </div>
  );
}

export function AuthSubmit({ pending, pendingLabel, children, disabled }: {
  pending?: boolean; pendingLabel?: string; children: React.ReactNode; disabled?: boolean;
}) {
  return (
    <button type="submit" disabled={pending || disabled} aria-busy={pending || undefined}
            className="flex h-11 w-full items-center justify-between gap-3 rounded-none bg-oxblood px-5 text-base font-medium text-white transition-colors hover:bg-oxblood/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-oxblood disabled:cursor-not-allowed disabled:opacity-70">
      <span>{pending ? pendingLabel ?? "Please wait…" : children}</span>
      {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <ArrowRight className="size-5" aria-hidden />}
    </button>
  );
}

/** Secondary full-width action (outline). */
export function AuthSecondary({ href, onClick, children }: { href?: string; onClick?: () => void; children: React.ReactNode }) {
  const cls = "flex h-11 w-full items-center justify-center gap-2 border border-carbon/35 bg-paper px-5 text-base font-medium hover:bg-stone focus-visible:outline-2 focus-visible:outline-oxblood";
  return href ? <Link href={href} className={cls}>{children}</Link> : <button type="button" onClick={onClick} className={cls}>{children}</button>;
}

export function AuthTextLink({ href, children }: { href: string; children: React.ReactNode }) {
  return <Link href={href} className="w-fit text-[15px] text-oxblood underline-offset-4 hover:underline">{children}</Link>;
}

/** Thin rule with a small centred label between two sign-in methods ("OR CONTINUE WITH"). */
export function MethodDivider({ label }: { label: string }) {
  return (
    <div data-testid="method-divider" className="flex items-center gap-3 text-[11px] font-medium uppercase tracking-[0.14em] text-carbon/70">
      <span className="h-px flex-1 bg-carbon/15" aria-hidden />
      {label}
      <span className="h-px flex-1 bg-carbon/15" aria-hidden />
    </div>
  );
}

/** Status/summary box (errors, "Email delivery", "Access status"…). */
export function AuthNotice({ tone = "info", title, children, role }: {
  tone?: "info" | "error" | "success"; title?: string; children: React.ReactNode; role?: "alert" | "status";
}) {
  return (
    <div role={role ?? (tone === "error" ? "alert" : "status")}
         className={cn("grid gap-1 border-l-4 px-4 py-3 text-[15px]",
           tone === "error" ? "border-destructive bg-destructive/5" : tone === "success" ? "border-live bg-[#dce7df]/60" : "border-carbon/40 bg-stone")}>
      {title && <p className="font-medium">{title}</p>}
      <div className="text-carbon/85">{children}</div>
    </div>
  );
}
