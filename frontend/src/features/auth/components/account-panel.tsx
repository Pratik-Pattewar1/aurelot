"use client";

import { Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

const ROLE = { bidder: "User", admin: "Admin", owner: "Owner" } as const;

export function AccountPanel() {
  const { data: me, isPending } = useMe();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  if (isPending || !me) return <Skeleton className="h-40 rounded-2xl" />;

  async function remove() {
    setBusy(true);
    try {
      await authedApi("/me", { method: "DELETE" });
      await getSupabaseBrowserClient().auth.signOut();
      toast.success("Your account has been deleted");
      router.replace("/marketplace");
      router.refresh();
    } catch (e) {
      setOpen(false);
      toast.error(e instanceof ApiError ? e.message : "Could not delete the account");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="grid gap-5 rounded-2xl bg-card p-6 ring-1 ring-foreground/10">
      <dl className="grid gap-2 text-sm sm:grid-cols-[140px_1fr]">
        <dt className="text-muted-foreground">Name</dt><dd>{me.full_name || "—"}</dd>
        <dt className="text-muted-foreground">Email</dt><dd>{me.email}</dd>
        <dt className="text-muted-foreground">Account type</dt><dd>{ROLE[me.role]}</dd>
        <dt className="text-muted-foreground">Member since</dt><dd>{formatDateTime(me.created_at)}</dd>
      </dl>
      {me.role !== "owner" && (
        <div className="grid gap-2 border-t pt-5">
          <p className="text-sm text-muted-foreground">
            Deleting your account is permanent. Accounts that have placed bids or created auctions are part of other
            people&apos;s verifiable results and cannot be deleted; the platform owner can suspend them instead.
          </p>
          <Button variant="destructive" className="justify-self-start" onClick={() => setOpen(true)}>
            <Trash2 aria-hidden /> Delete my account
          </Button>
        </div>
      )}
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete your account permanently?</AlertDialogTitle>
            <AlertDialogDescription>You will be signed out and cannot sign in with this account again.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>Keep my account</AlertDialogCancel>
            <Button variant="destructive" disabled={busy} onClick={remove}>{busy ? "Deleting…" : "Delete account"}</Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
