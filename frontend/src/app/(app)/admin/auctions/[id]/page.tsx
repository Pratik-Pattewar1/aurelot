import type { Metadata } from "next";

import { AdminOnly } from "@/features/admin/components/admin-only";
import { AuctionEditor } from "@/features/admin/components/auction-editor";

export const metadata: Metadata = { title: "Manage auction" };

export default async function ManageAuctionPage(props: PageProps<"/admin/auctions/[id]">) {
  const { id } = await props.params;
  return (
    <AdminOnly next={`/admin/auctions/${id}`}>
      <AuctionEditor id={id} />
    </AdminOnly>
  );
}
