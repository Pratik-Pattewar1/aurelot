import "server-only";

import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";

import { buttonVariants } from "@/components/ui/button";
import { getServerMe } from "@/lib/api/server";

/** Server-side gate for OWNER pages: children render (and ship to the browser) only for owners. */
export async function OwnerOnly({ next, children }: { next: string; children: React.ReactNode }) {
  const me = await getServerMe();
  if (!me) redirect(`/login?next=${encodeURIComponent(next)}`);
  if (me.role !== "owner") {
    return (
      <div className="mx-auto grid max-w-md justify-items-center gap-4 py-16 text-center" role="alert">
        <ShieldAlert className="size-10 text-destructive" aria-hidden />
        <h1 className="font-heading text-3xl">Owner only</h1>
        <p className="text-muted-foreground">
          The Owner Dashboard is available to the platform owner. Your account has the <strong>{me.role}</strong> role.
        </p>
        <Link href="/marketplace" className={buttonVariants({ variant: "outline" })}>Back to marketplace</Link>
      </div>
    );
  }
  return <>{children}</>;
}
