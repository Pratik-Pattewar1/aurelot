import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminAuctions } from "@/features/admin/components/admin-auctions";
import { AdminForbidden } from "@/features/admin/components/admin-forbidden";
import { getServerMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "Admin" };

/**
 * Server-side role gate (presentation tier). The check lives in the PAGE, not a
 * layout: Next.js renders layouts and pages in parallel, so a layout gate cannot
 * stop the page's markup from being produced and sent to non-admins.
 * FastAPI independently enforces role = admin on every /admin endpoint.
 */
export default async function AdminPage() {
  const me = await getServerMe();
  if (!me) redirect("/login?next=/admin");
  if (me.role !== "admin") return <AdminForbidden email={me.email} />;

  return (
    <div className="grid gap-8">
      <header className="grid gap-2">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Administration</p>
        <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">Auction control room</h1>
        <p className="max-w-2xl text-muted-foreground">
          Every auction on the network, including drafts that bidders cannot see.
        </p>
      </header>
      <AdminAuctions />
    </div>
  );
}
