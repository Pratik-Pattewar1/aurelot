import type { Metadata } from "next";

import { AdminOnly } from "@/features/admin/components/admin-only";
import { IntegrityDashboard } from "@/features/admin/components/integrity-dashboard";

export const metadata: Metadata = { title: "Bid integrity" };

export default function IntegrityPage() {
  return (
    <AdminOnly next="/admin/integrity">
      <div className="grid gap-8">
        <header className="grid gap-2">
          <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Administration</p>
          <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">Bid integrity monitor</h1>
          <p className="max-w-2xl text-muted-foreground">
            Unusual bidding activity, explained. Built from activity metadata only; bid amounts are never analysed.
            Every flag needs a human decision.
          </p>
        </header>
        <IntegrityDashboard />
      </div>
    </AdminOnly>
  );
}
