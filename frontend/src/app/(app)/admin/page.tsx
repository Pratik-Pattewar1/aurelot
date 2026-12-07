import { Plus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { buttonVariants } from "@/components/ui/button";
import { AdminAuctions } from "@/features/admin/components/admin-auctions";
import { AdminOnly } from "@/features/admin/components/admin-only";

export const metadata: Metadata = { title: "Auction control room" };

export default function AdminPage() {
  return (
    <AdminOnly next="/admin">
      <PageIntro
        crumbs={[{ label: "Admin", href: "/admin" }, { label: "Auctions" }]}
        title="Auction control room"
        description="Your auctions in every state, including drafts that bidders cannot see."
        aside={
          <Link href="/admin/auctions/new" className={buttonVariants({ className: "h-10 rounded-sm px-4" })}>
            <Plus aria-hidden /> New auction
          </Link>
        }
      />
      <PageBody><AdminAuctions /></PageBody>
    </AdminOnly>
  );
}
