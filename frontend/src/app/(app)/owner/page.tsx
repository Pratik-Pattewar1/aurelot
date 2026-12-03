import type { Metadata } from "next";

import { OwnerOnly } from "@/features/admin/components/owner-only";
import { OwnerDashboard } from "@/features/owner/owner-dashboard";

export const metadata: Metadata = { title: "Owner Dashboard" };

export default function OwnerPage() {
  return (
    <OwnerOnly next="/owner">
      <div className="grid gap-8">
        <header className="grid gap-2">
          <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Owner</p>
          <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">Owner Dashboard</h1>
          <p className="max-w-2xl text-muted-foreground">
            Platform traffic, users, auctions and AI usage. Aggregates only: sealed bids stay sealed for everyone, including the owner.
          </p>
        </header>
        <OwnerDashboard />
      </div>
    </OwnerOnly>
  );
}
