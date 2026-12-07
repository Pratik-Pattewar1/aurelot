import { Lock } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { Marketplace } from "@/features/auctions/components/marketplace";

export const metadata: Metadata = { title: "Browse auctions" };

export default function MarketplacePage() {
  return (
    <>
      {/* useSearchParams() (page, filters, query in the URL) requires a Suspense boundary */}
      <Suspense>
        <Marketplace
          intro={{
            crumbs: [{ label: "AURELOT", href: "/" }, { label: "Marketplace" }],
            title: "Browse auctions",
            description: "Discover objects and explore public sealed-bid auctions.",
            aside: (
              <div className="grid max-w-64 gap-1 border-l border-oxblood/40 pl-5 text-sm">
                <p className="flex items-center gap-2 font-medium"><Lock className="size-4 text-oxblood" aria-hidden /> Every bid is sealed</p>
                <p className="text-muted-foreground">Bid amounts stay confidential until the auction closes.</p>
              </div>
            ),
          }}
        />
      </Suspense>
    </>
  );
}
