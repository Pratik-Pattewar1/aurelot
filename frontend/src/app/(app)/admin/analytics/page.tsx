import type { Metadata } from "next";

import { AdminOnly } from "@/features/admin/components/admin-only";
import { AnalyticsDashboard } from "@/features/admin/components/analytics-dashboard";

export const metadata: Metadata = { title: "Analytics" };

export default function AnalyticsPage() {
  return (
    <AdminOnly next="/admin/analytics">
      <div className="grid gap-8">
        <header className="grid gap-2">
          <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Administration</p>
          <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">Analytics</h1>
          <p className="max-w-2xl text-muted-foreground">
            How the network is performing. Money figures appear only after auctions close; live bids are counted, never valued.
          </p>
        </header>
        <AnalyticsDashboard />
      </div>
    </AdminOnly>
  );
}
