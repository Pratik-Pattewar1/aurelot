import type { Metadata } from "next";

import { PageBody } from "@/components/layout/page-intro";
import { AdminOnly } from "@/features/admin/components/admin-only";
import { CreateAuction } from "@/features/admin/components/create-auction";

export const metadata: Metadata = { title: "New auction" };

export default function NewAuctionPage() {
  return (
    <AdminOnly next="/admin/auctions/new">
      <PageBody><CreateAuction /></PageBody>
    </AdminOnly>
  );
}
