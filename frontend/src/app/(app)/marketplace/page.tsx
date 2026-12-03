import type { Metadata } from "next";
import { Suspense } from "react";

import { Marketplace } from "@/features/auctions/components/marketplace";

export const metadata: Metadata = { title: "Marketplace" };

export default function MarketplacePage() {
  return (
    <div className="grid gap-8">
      <header className="grid gap-2">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Silent auctions</p>
        <h1 className="font-heading text-4xl tracking-tight sm:text-5xl">The marketplace</h1>
        <p className="max-w-2xl text-muted-foreground">
          Every bid is sealed. You will never see another bidder&apos;s offer, and they will never see yours,
          until the auction closes and the winner is revealed.
        </p>
      </header>
      {/* useSearchParams() (page, filters, query in the URL) requires a Suspense boundary */}
      <Suspense>
        <Marketplace />
      </Suspense>
    </div>
  );
}
