import type { Metadata } from "next";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { AdminOnly } from "@/features/admin/components/admin-only";
import { AnalyticsDashboard } from "@/features/admin/components/analytics-dashboard";

export const metadata: Metadata = { title: "Analytics" };

export default function AnalyticsPage() {
  return (
    <AdminOnly next="/admin/analytics">
      <PageIntro
        crumbs={[{ label: "Admin", href: "/admin" }, { label: "Network performance" }]}
        title="Analytics"
        description="How your auctions are performing. Money figures appear only after auctions close; live bids are counted, never valued."
      />
      <PageBody><AnalyticsDashboard /></PageBody>
    </AdminOnly>
  );
}
