"use client";

import { CheckCircle2 } from "lucide-react";
import { useSearchParams } from "next/navigation";

/** Shown on the landing page right after a self-service account deletion. */
export function DeletedNotice() {
  const outcome = useSearchParams().get("account_deleted");
  if (!outcome) return null;
  return (
    <div role="status" data-testid="account-deleted-notice"
      className="page-container mt-2 flex items-start gap-3 rounded-sm border border-live/30 bg-[#dce7df] py-3 text-sm">
      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-live" aria-hidden />
      <p>
        <span className="font-medium">Your account has been deleted.</span> You have been signed out on every device.
        {outcome === "anonymized"
          ? " Your personal details were removed; your past sealed bids and auctions remain in the record under an anonymous ID so other participants' results stay verifiable."
          : " All of your account data was removed."}
      </p>
    </div>
  );
}
