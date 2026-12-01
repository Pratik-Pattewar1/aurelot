import { ShieldAlert } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

export function AdminForbidden({ email }: { email: string | null }) {
  return (
    <div className="mx-auto grid max-w-md justify-items-center gap-4 py-16 text-center" role="alert">
      <ShieldAlert className="size-10 text-destructive" aria-hidden />
      <h1 className="font-heading text-3xl">Administrators only</h1>
      <p className="text-muted-foreground">
        Your account{email ? ` (${email})` : ""} has the <strong>bidder</strong> role. Ask an administrator if you
        need access.
      </p>
      <Link href="/marketplace" className={buttonVariants({ variant: "outline" })}>
        Back to marketplace
      </Link>
    </div>
  );
}
