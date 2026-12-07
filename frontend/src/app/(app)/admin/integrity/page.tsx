import type { Metadata } from "next";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { AdminOnly } from "@/features/admin/components/admin-only";
import { IntegrityDashboard } from "@/features/admin/components/integrity-dashboard";

export const metadata: Metadata = { title: "Bid integrity" };

export default function IntegrityPage() {
  return (
    <AdminOnly next="/admin/integrity">
      <PageIntro
        crumbs={[{ label: "Admin", href: "/admin" }, { label: "Platform oversight" }]}
        title="Bid integrity monitor"
        description="Unusual bidding activity, explained from activity metadata only; bid amounts are never analysed. Every flag needs a human decision."
      />
      <PageBody><IntegrityDashboard /></PageBody>
    </AdminOnly>
  );
}
