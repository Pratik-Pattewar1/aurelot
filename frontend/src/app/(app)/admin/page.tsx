import type { Metadata } from "next";

import { AdminAuctions } from "@/features/admin/components/admin-auctions";

export const metadata: Metadata = { title: "Admin" };

export default function AdminPage() {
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
