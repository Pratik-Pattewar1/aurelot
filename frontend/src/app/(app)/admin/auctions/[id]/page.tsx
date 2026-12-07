import type { Metadata } from "next";

import { PageBody } from "@/components/layout/page-intro";
import { AdminOnly } from "@/features/admin/components/admin-only";
import { AuctionEditor } from "@/features/admin/components/auction-editor";

export const metadata: Metadata = { title: "Manage auction" };

export default async function ManageAuctionPage(props: PageProps<"/admin/auctions/[id]">) {
  const { id } = await props.params;
  return (
    <AdminOnly next={`/admin/auctions/${id}`}>
      <PageBody><AuctionEditor id={id} /></PageBody>
    </AdminOnly>
  );
}
