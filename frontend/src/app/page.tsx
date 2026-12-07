import { ArrowRight, Download } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { Suspense } from "react";

import { LogoLockup } from "@/components/brand";
import { SiteFooter } from "@/components/layout/site-footer";
import { buttonVariants } from "@/components/ui/button";
import { DeletedNotice } from "@/features/landing/deleted-notice";
import { DiscoverAuctions } from "@/features/landing/discover-auctions";
import { Faq } from "@/features/landing/faq";
import { LandingHeader } from "@/features/landing/landing-header";
import { cn } from "@/lib/utils";

/*
 * Figma 02 "AURELOT / The Sealed Lot". Copy follows the approved frames. The hero lot and the
 * receipt preview are explicitly labelled as illustrative samples, exactly as approved; the
 * catalogue below shows real public auctions only.
 */
const JOURNEY = [
  ["Your offer is sealed.", "Your amount is stored encrypted, committed cryptographically and paired with a verifiable receipt."],
  ["Your offer is updated.", "Change your own offer before the deadline. Other bidders still cannot see your amount."],
  ["Revealed and verified.", "The auction closes automatically. Bids are revealed and verified; fixed auction rules select the winner."],
] as const;
const PRIVATE_BY_DESIGN = [
  ["Encrypted bid storage", "AES-256-GCM protects stored bid amounts."],
  ["A commitment you can check", "SHA-256 helps verify the revealed bid against its committed record."],
  ["A receipt you can keep", "Save your verifiable receipt or download a PDF."],
] as const;
const AUDIENCES = [
  { title: "For bidders", items: [
    ["Explore freely.", "Browse without an account and use smart search to find relevant auctions."],
    ["Make it your offer.", "Place private bids and revise them before the deadline."],
    ["Keep proof. Stay informed.", "Receive verifiable receipts and relevant auction updates."],
  ] },
  { title: "For auction organisers", items: [
    ["Run your auction.", "Authorised organisers can create and manage their own auctions."],
    ["Show the full picture.", "Upload product photographs and manage your auction activity."],
    ["Start with a better draft.", "Use optional AI-assisted listing descriptions, then review and publish."],
  ] },
] as const;
const CATEGORY_TILES = [
  { name: "Furniture", note: "Seating, lighting and objects for a space.", img: "/brand/category-furniture.webp" },
  { name: "Electronics", note: "Cameras, turntables and audio.", img: "/brand/category-electronics.webp" },
] as const;

const H2 = "font-heading text-4xl leading-[1.08] tracking-tight sm:text-5xl lg:text-[56px]";
const primaryCta = cn(buttonVariants(), "h-14 gap-3 rounded-sm px-6 text-[15px]");
const secondaryCta = cn(buttonVariants({ variant: "outline" }), "h-14 gap-3 rounded-sm border-carbon/70 bg-transparent px-6 text-[15px] hover:bg-plinth/60");

export default function LandingPage() {
  return (
    <div className="flex min-h-svh flex-col bg-stone">
      <LandingHeader />
      <Suspense><DeletedNotice /></Suspense>

      <main className="flex-1">
        {/* Object-stage hero */}
        <section className="page-container grid gap-8 pb-16 pt-6 lg:grid-cols-[288px_minmax(0,1fr)] lg:gap-x-[72px] lg:pb-20">
          <h1 className="font-heading text-[44px] leading-[1.02] tracking-tight sm:text-7xl lg:col-span-2 lg:max-w-[1160px] lg:text-[92px]">
            Sealed-bid auctions you can verify.
          </h1>
          <div className="grid content-start gap-8 lg:row-start-2">
            <div className="grid gap-5">
              <p className="hidden text-xs text-muted-foreground lg:block">Featured illustrative lot</p>
              <p className="text-[17px] leading-relaxed">
                Browse objects, place a private offer, and keep a receipt you can verify when the auction closes.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 lg:grid lg:justify-items-start">
              <Link href="/marketplace" className={primaryCta}>Browse auctions <ArrowRight aria-hidden /></Link>
              <Link href="/register" className={secondaryCta}>Create account <ArrowRight aria-hidden /></Link>
            </div>
            <div className="hidden gap-4 pt-16 lg:grid">
              <p className="font-heading text-5xl leading-[1.15]">Bentwood lounge chair</p>
              <p className="text-xs text-muted-foreground">AI-generated object • Sample auction</p>
            </div>
          </div>

          <figure className="grid gap-4 lg:row-start-2">
            <div className="relative">
              <div className="relative aspect-[800/632] overflow-hidden rounded-sm bg-plinth lg:mr-[120px]">
                <Image src="/brand/featured-lot-bentwood-lounge-chair.webp" alt="Illustrative bentwood lounge chair with a woven seat"
                       fill priority sizes="(min-width: 1024px) 800px, 100vw" className="object-cover" />
              </div>
              <SampleTicket className="mt-4 sm:absolute sm:bottom-6 sm:right-6 sm:mt-0 sm:w-[340px] lg:right-0" />
            </div>
            <figcaption className="text-xs text-muted-foreground">
              <span className="lg:hidden">Bentwood lounge chair · AI-generated object • Sample auction. </span>
              Public browsing. Confidential offers. Verifiable receipts.
            </figcaption>
          </figure>
        </section>

        {/* Discover auctions */}
        <section id="auctions" className="scroll-mt-4 bg-stone pb-20 pt-4" aria-labelledby="discover-title">
          <div className="page-container grid grid-cols-1 gap-7">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <h2 id="discover-title" className={H2}>Discover auctions.</h2>
              <Link href="/marketplace" className="inline-flex items-center gap-3 text-[15px] font-medium text-oxblood hover:underline">
                View all auctions <ArrowRight className="size-5" aria-hidden />
              </Link>
            </div>
            <p className="-mt-2 text-xs text-muted-foreground">Public auctions from the live marketplace • Every bid stays sealed until close.</p>
            <DiscoverAuctions />

            <div className="grid gap-6 pt-8">
              <h3 className="text-2xl font-medium">Browse by interest</h3>
              <ul className="grid gap-6 md:grid-cols-2">
                {CATEGORY_TILES.map((c) => (
                  <li key={c.name}>
                    <Link href={`/marketplace?category=${encodeURIComponent(c.name)}`}
                          className="group grid min-h-40 grid-cols-[120px_minmax(0,1fr)] items-center gap-6 overflow-hidden rounded-sm bg-plinth/70 transition-colors hover:bg-plinth sm:grid-cols-[168px_minmax(0,1fr)]">
                      <span className="relative h-full min-h-40">
                        <Image src={c.img} alt="" fill sizes="168px" className="object-cover" />
                      </span>
                      <span className="grid gap-2 pr-6">
                        <span className="text-2xl font-medium">{c.name}</span>
                        <span className="text-[15px] text-muted-foreground">{c.note}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        {/* Sealed bidding & trust */}
        <section id="how-it-works" className="scroll-mt-4 bg-carbon py-20 text-white lg:py-[88px]" aria-labelledby="trust-title">
          <div className="page-container grid gap-10">
            <div className="grid gap-5">
              <h2 id="trust-title" className={H2}>Private doesn&rsquo;t mean unprovable.</h2>
              <p className="text-[17px] text-white/80">A private offer should still leave a clear trail. Here’s the complete journey.</p>
            </div>
            <ol className="grid gap-8 md:grid-cols-3 md:gap-6">
              {JOURNEY.map(([t, b], i) => (
                <li key={t} className={cn("grid content-start gap-3 border-t-2 pt-6", i === 0 ? "border-white" : "border-white/25")}>
                  <p className="font-medium">{t}</p>
                  <p className="text-[15px] leading-relaxed text-white/75">{b}</p>
                </li>
              ))}
            </ol>
            <div id="trust" className="grid scroll-mt-4 items-center gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-16">
              <SampleReceipt />
              <div className="grid gap-7">
                <h3 className="text-2xl font-medium">Private by design.</h3>
                <dl className="grid gap-6">
                  {PRIVATE_BY_DESIGN.map(([t, b]) => (
                    <div key={t} className="grid gap-1.5">
                      <dt className="font-medium">{t}</dt>
                      <dd className="text-[15px] text-white/75">{b}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </div>
            <div className="grid gap-6 border-t border-white/15 pt-10 md:grid-cols-[520px_minmax(0,1fr)] md:gap-10">
              <p className="text-2xl font-medium leading-snug">The auction rules decide.<br />Not an algorithm’s opinion.</p>
              <p className="text-[15px] leading-relaxed text-white/75">
                AI never selects auction winners. Unusual bidding activity may be flagged for human administrative review—not automatic punishment.
              </p>
            </div>
          </div>
        </section>

        {/* Bidders & organisers */}
        <section id="features" className="scroll-mt-4 bg-stone py-20 lg:py-24" aria-labelledby="participate-title">
          <div className="page-container grid gap-12">
            <h2 id="participate-title" className={H2}>Two ways to participate.</h2>
            {AUDIENCES.map((group) => (
              <div key={group.title} className="grid gap-6 lg:grid-cols-[232px_minmax(0,1fr)] lg:gap-12">
                <h3 className="text-2xl font-medium">{group.title}</h3>
                <ul className="grid gap-6 sm:grid-cols-3">
                  {group.items.map(([t, b]) => (
                    <li key={t} className="grid content-start gap-3">
                      <p className="font-medium">{t}</p>
                      <p className="text-[15px] leading-relaxed text-muted-foreground">{b}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        {/* Questions */}
        <section id="faq" className="scroll-mt-4 bg-stone pb-20 pt-8" aria-labelledby="faq-title">
          <div className="page-container grid gap-8">
            <h2 id="faq-title" className={H2}>Questions, answered.</h2>
            <Faq />
          </div>
        </section>

        {/* Closing invitation */}
        <section className="bg-plinth/70 py-16" aria-labelledby="closing-title">
          <div className="page-container flex flex-wrap items-center justify-between gap-8">
            <div className="grid gap-4">
              <h2 id="closing-title" className={H2}>Browse the next auction.</h2>
              <p className="text-[17px]">No account needed to explore.</p>
            </div>
            <Link href="/marketplace" className={cn(primaryCta, "h-16")}>Browse auctions <ArrowRight aria-hidden /></Link>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}

/** Figma "Featured lot / Sample auction ticket". Clearly a sample: no real auction, price or timer. */
function SampleTicket({ className }: { className?: string }) {
  return (
    <aside aria-label="Sample auction ticket" className={cn("grid gap-1 border-t-[6px] border-oxblood bg-paper p-6 shadow-[0_12px_32px_-16px_rgb(22_22_26/0.4)]", className)}>
      <p className="font-mono text-xs uppercase tracking-[0.08em] text-muted-foreground">Sample auction / 001</p>
      <p className="mt-3 text-[15px] text-live">Live · Closes in 02h 18m</p>
      <p className="mt-3 text-xs text-muted-foreground">Starting price</p>
      <p className="text-2xl font-medium">₹18,000</p>
      <p className="mt-4 text-[15px]">Your offer stays sealed</p>
      <p className="font-mono text-3xl tracking-[0.1em]" aria-label="Hidden amount">₹••,•••</p>
      <p className="mt-4 text-xs text-muted-foreground">Sign in to place a confidential bid</p>
    </aside>
  );
}

/** Figma "Sealed-bid sequence" receipt preview, labelled as a sample (no real commitment). */
function SampleReceipt() {
  return (
    <div className="grid gap-5 rounded-sm bg-paper p-6 text-carbon shadow-[0_20px_48px_-24px_rgb(0_0_0/0.6)] sm:p-8" aria-label="Sample receipt">
      <div className="flex items-center justify-between gap-4 border-b border-plinth pb-4">
        <LogoLockup className="h-8 min-w-0" />
        <span className="rounded-sm bg-plinth px-2.5 py-1 text-xs">Sample receipt</span>
      </div>
      <p className="text-2xl font-medium">Your offer is sealed.</p>
      <div className="grid gap-1">
        <p className="text-xs text-muted-foreground">Confidential bid amount</p>
        <p className="font-mono text-3xl tracking-[0.1em]" aria-label="Hidden amount">₹••,•••</p>
      </div>
      <div className="grid gap-1">
        <p className="text-xs text-muted-foreground">Illustrative commitment fragment</p>
        <p className="font-mono text-sm">sample: c42e…8a91</p>
      </div>
      <div className="flex items-center justify-between gap-4 text-xs">
        <span className="text-oxblood">Awaiting closure</span>
        <span className="inline-flex items-center gap-1">PDF receipt <Download className="size-3.5" aria-hidden /></span>
      </div>
    </div>
  );
}
