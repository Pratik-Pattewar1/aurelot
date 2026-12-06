"use client";

import { AlertTriangle, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { OAUTH_ERRORS } from "@/features/auth/oauth";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

interface Preview {
  allowed: boolean;
  reason?: string;
  has_password: boolean;
  has_google: boolean;
  bids: number;
  wins: number;
  drafts: number;
  finished_auctions: number;
  blockers: string[];
  outcome: "erase" | "anonymize";
  reauth_method: "password" | "google";
  recently_authenticated: boolean;
}
type Step = "review" | "reauth" | "confirm";
const CONFIRM_WORD = "DELETE";

/**
 * Account Settings → Danger Zone → Delete Account (Users and Admins only; never rendered for the Owner,
 * and FastAPI refuses the Owner regardless). Steps: consequences → recent sign-in (password or
 * Google) → type DELETE → final button. FastAPI re-checks every rule.
 */
export function DangerZone({ email }: { email: string | null }) {
  const searchParams = useSearchParams();
  // Returning from Google re-authentication: /account?delete=confirm
  const [open, setOpen] = useState(searchParams.get("delete") === "confirm");
  const [step, setStep] = useState<Step>("review");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loadedFor, setLoadedFor] = useState(false);
  const [error, setError] = useState<string | null>(
    searchParams.get("error") ? (OAUTH_ERRORS[searchParams.get("error") ?? ""] ?? OAUTH_ERRORS.oauth_failed) : null,
  );
  const [busy, setBusy] = useState(false);
  const [typed, setTyped] = useState("");

  async function load(goToConfirmIfFresh: boolean) {
    setPreview(null);
    try {
      const p = await authedApi<Preview>("/me/deletion-preview");
      setPreview(p);
      if (goToConfirmIfFresh && p.recently_authenticated && !p.blockers?.length) setStep("confirm");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load your account details.");
    }
  }
  if (open && !loadedFor) {
    // Adjust-during-render: start loading once when the dialog opens.
    setLoadedFor(true);
    void load(searchParams.get("delete") === "confirm");
  }

  function close() {
    setOpen(false);
    setLoadedFor(false);
    setStep("review");
    setTyped("");
  }

  async function reauthWithPassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email) return;
    setError(null);
    setBusy(true);
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    const { error: e } = await getSupabaseBrowserClient().auth.signInWithPassword({ email, password });
    setBusy(false);
    if (e) return setError("That password is not correct.");
    setStep("confirm");
  }

  async function remove() {
    setError(null);
    setBusy(true);
    try {
      const r = await authedApi<{ outcome: "erased" | "anonymized" }>("/me", { method: "DELETE" });
      // Every session was revoked server-side; clear this browser's cookies too.
      await getSupabaseBrowserClient().auth.signOut({ scope: "local" }).catch(() => undefined);
      window.location.replace(`/?account_deleted=${r.outcome}`);
    } catch (e) {
      setBusy(false);
      if (e instanceof ApiError && e.code === "reauth_required") {
        setStep("reauth");
        setError("For your security, confirm it is you again (the confirmation is valid for 5 minutes).");
      } else {
        setError(e instanceof ApiError ? e.message : "The account could not be deleted. Please try again.");
      }
    }
  }

  return (
    <section className="grid gap-3 rounded-2xl border border-destructive/40 p-6" aria-labelledby="danger-zone" data-testid="danger-zone">
      <h2 id="danger-zone" className="flex items-center gap-2 font-heading text-xl text-destructive">
        <AlertTriangle className="size-5" aria-hidden /> Danger zone
      </h2>
      <p className="text-sm text-muted-foreground">
        Permanently delete your account and sign out everywhere. You will be shown exactly what is removed and what must
        be kept before anything happens.
      </p>
      {error && !open && (
        <Alert variant="destructive" role="alert"><AlertDescription>{error}</AlertDescription></Alert>
      )}
      <Button variant="destructive" className="justify-self-start" onClick={() => { setError(null); setOpen(true); }}>
        <Trash2 aria-hidden /> Delete account
      </Button>

      <AlertDialog open={open} onOpenChange={(o) => (o ? setOpen(true) : close())}>
        <AlertDialogContent className="max-h-[90svh] overflow-y-auto">
          <AlertDialogHeader>
            <AlertDialogTitle>
              {step === "review" ? "Delete your account?" : step === "reauth" ? "Confirm it is you" : "Final confirmation"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {step === "review" ? "Read what will happen before you continue."
                : step === "reauth" ? "Deleting an account requires a fresh sign-in (valid for 5 minutes)."
                  : "This cannot be undone."}
            </AlertDialogDescription>
          </AlertDialogHeader>

          {error && <Alert variant="destructive" role="alert"><AlertDescription>{error}</AlertDescription></Alert>}
          {!preview && !error && <p className="text-sm text-muted-foreground" role="status">Loading your account details…</p>}

          {preview && step === "review" && (
            <div className="grid gap-3 text-sm" data-testid="deletion-review">
              <div>
                <p className="font-medium">Removed permanently</p>
                <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                  <li>Your name, email address and sign-in methods ({[preview.has_password && "password", preview.has_google && "Google"].filter(Boolean).join(" and ") || "none"})</li>
                  <li>Every active session on every device</li>
                  <li>Your registration IP address, approximate location and notifications</li>
                  {preview.drafts > 0 && <li>{preview.drafts} draft auction(s) and their photos</li>}
                </ul>
              </div>
              {preview.outcome === "anonymize" ? (
                <div>
                  <p className="font-medium">Kept, without your name or email</p>
                  <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                    {preview.bids > 0 && <li>{preview.bids} sealed bid revision(s): encrypted amounts and SHA-256 receipts stay so every participant can still verify results</li>}
                    {preview.wins > 0 && <li>{preview.wins} auction result(s) you won, shown as “Deleted account”</li>}
                    {preview.finished_auctions > 0 && <li>{preview.finished_auctions} finished auction(s) you ran, with their results</li>}
                    <li>Tamper-evident audit log entries, which refer only to an anonymous ID</li>
                  </ul>
                </div>
              ) : (
                <p className="text-muted-foreground">You have no bids or auctions on record, so nothing about you is kept.</p>
              )}
              {preview.blockers.length > 0 && (
                <Alert variant="destructive" role="alert" data-testid="deletion-blockers">
                  <AlertDescription>
                    <p className="font-medium">You can’t delete this account yet:</p>
                    <ul className="mt-1 list-disc pl-5">{preview.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
                  </AlertDescription>
                </Alert>
              )}
            </div>
          )}

          {preview && step === "reauth" && (
            preview.reauth_method === "password" ? (
              <form id="reauth-form" onSubmit={reauthWithPassword} className="grid gap-2">
                <Label htmlFor="reauth-password">Password for {email}</Label>
                <Input id="reauth-password" name="password" type="password" autoComplete="current-password" required className="h-10" />
              </form>
            ) : (
              <div className="grid gap-2 text-sm">
                <p className="text-muted-foreground">You signed up with Google. Confirm with the same Google account ({email}); you will come back here.</p>
                <a href={`/auth/oauth/start?mode=reauth&next=${encodeURIComponent("/account?delete=confirm")}`}
                  data-testid="reauth-google"
                  className="inline-flex h-10 items-center justify-center rounded-lg border px-3 text-sm font-medium hover:bg-muted/60">
                  Confirm with Google
                </a>
              </div>
            )
          )}

          {preview && step === "confirm" && (
            <div className="grid gap-2">
              <Label htmlFor="confirm-word">Type <span className="font-mono font-semibold">{CONFIRM_WORD}</span> to confirm</Label>
              <Input id="confirm-word" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" className="h-10" />
            </div>
          )}

          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>Keep my account</AlertDialogCancel>
            {preview && step === "review" && (
              <Button variant="destructive" disabled={preview.blockers.length > 0}
                onClick={() => { setError(null); setStep("reauth"); /* always re-confirm identity explicitly */ }}>
                Continue
              </Button>
            )}
            {preview && step === "reauth" && preview.reauth_method === "password" && (
              <Button variant="destructive" type="submit" form="reauth-form" disabled={busy}>{busy ? "Checking…" : "Confirm password"}</Button>
            )}
            {preview && step === "confirm" && (
              <Button variant="destructive" disabled={busy || typed !== CONFIRM_WORD} onClick={remove} data-testid="final-delete">
                {busy ? "Deleting…" : "Permanently delete my account"}
              </Button>
            )}
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
