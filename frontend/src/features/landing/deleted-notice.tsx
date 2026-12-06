"use client";

import { CheckCircle2 } from "lucide-react";
import { useSearchParams } from "next/navigation";

/** Shown on the landing page right after a self-service account deletion. */
export function DeletedNotice() {
  const outcome = useSearchParams().get("account_deleted");
  if (!outcome) return null;
  return (
    <div role="status" data-testid="account-deleted-notice"
      className="mx-auto mt-2 flex w-full max-w-6xl items-start gap-3 rounded-xl border border-brass/40 bg-brass/10 px-4 py-3 text-sm sm:px-6">
      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-brass" aria-hidden />
      <p>
        <span className="font-medium">Your account has been deleted.</span> You have been signed out on every device.
        {outcome === "anonymized"
          ? " Your personal details were removed; your past sealed bids and auctions remain in the record under an anonymous ID so other participants' results stay verifiable."
          : " All of your account data was removed."}
      </p>
    </div>
  );
}
