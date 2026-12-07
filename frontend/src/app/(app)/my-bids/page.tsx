import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { buttonVariants } from "@/components/ui/button";
import { MyBids } from "@/features/bidding/components/my-bids";
import { getServerMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "My Bids" };

export default async function MyBidsPage() {
  const me = await getServerMe();
  if (!me) redirect("/login?next=/my-bids");
  const intro = {
    crumbs: [{ label: "AURELOT", href: "/" }, { label: "My Bids" }],
    title: "My Bids",
    description: "Every auction you have bid on, with your sealed receipts and, after closing, your results.",
  };
  if (me.role !== "bidder") {
    // The API enforces this too (bidders_only): Admins and the Owner never bid.
    return (
      <>
        <PageIntro {...intro} />
        <PageBody>
          <div className="grid max-w-xl gap-3 rounded-sm border border-plinth bg-stone p-6">
            <p className="eyebrow text-oxblood">Bidder accounts only</p>
            <p>Administrators and the Owner cannot place bids, so there is nothing to show here.</p>
            <Link href="/marketplace" className={buttonVariants({ variant: "outline", className: "w-fit rounded-sm" })}>Browse auctions</Link>
          </div>
        </PageBody>
      </>
    );
  }
  return (
    <>
      <PageIntro {...intro} />
      <MyBids bidderId={me.id} />
    </>
  );
}
