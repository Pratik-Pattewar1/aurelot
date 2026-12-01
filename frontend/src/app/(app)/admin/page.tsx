import { Plus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { AdminAuctions } from "@/features/admin/components/admin-auctions";
import { AdminOnly } from "@/features/admin/components/admin-only";

export const metadata: Metadata = { title: "Admin" };

export default function AdminPage() {
  return (
    <AdminOnly next="/admin">
      <div className="grid gap-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="grid gap-2">
            <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Administration</p>
            <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">Auction control room</h1>
            <p className="max-w-2xl text-muted-foreground">
              Every auction on the network, including drafts that bidders cannot see.
            </p>
          </div>
          <Link href="/admin/auctions/new" className={buttonVariants({ size: "lg", className: "h-10 px-4" })}>
            <Plus aria-hidden /> New auction
          </Link>
        </header>
        <AdminAuctions />
      </div>
    </AdminOnly>
  );
}
