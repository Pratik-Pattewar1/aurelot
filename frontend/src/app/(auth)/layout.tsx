import { ArrowLeft } from "lucide-react";
import Image from "next/image";
import Link from "next/link";

import { Brand } from "@/components/brand";
import { AuthHeadline } from "@/features/auth/components/auth-headline";

/*
 * Figma 04 "Open folio": Stone page, brand + "Browse auctions", an illustrative left column
 * (labelled: not a live auction) and the white form folio. Below lg the illustration is hidden
 * and the folio comes first.
 */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="group/auth flex min-h-svh flex-col bg-stone">
      <header className="flex items-center justify-between gap-4 px-4 py-4 sm:px-8 lg:px-16 lg:py-5 lg:group-has-[[data-auth-dense]]/auth:py-3">
        <Brand className="[&_svg]:h-8 sm:[&_svg]:h-9" />
        <Link href="/marketplace" className="inline-flex items-center gap-1.5 text-[15px] text-oxblood hover:underline">
          <ArrowLeft className="size-4" aria-hidden /> Browse auctions
        </Link>
      </header>

      {/* Desktop: two balanced, vertically centred columns sized to fit a laptop viewport. */}
      <div className="grid flex-1 content-start gap-8 px-0 sm:content-center sm:px-8 lg:grid-cols-[minmax(0,380px)_minmax(0,500px)] lg:content-center lg:items-center lg:justify-center lg:gap-x-20 lg:px-16 xl:gap-x-32">
        <aside className="hidden content-start gap-5 lg:grid">
          <AuthHeadline />
          <p className="text-base leading-relaxed text-carbon/80">
            A sealed-bid auction marketplace.<br />Browse freely. Sign in when you’re ready to bid.
          </p>
          <figure className="grid gap-2">
            {/* Height follows the viewport (aspect ratio kept) so the column never forces a scroll. */}
            <div className="relative aspect-[400/316] h-[clamp(170px,30svh,280px)] max-w-full overflow-hidden bg-plinth">
              <Image src="/brand/featured-lot-bentwood-lounge-chair.webp" alt="Illustrative bentwood lounge chair" fill sizes="360px" className="object-cover" />
            </div>
            <figcaption className="text-[13px] text-muted-foreground">Illustrative object · Not a live auction</figcaption>
          </figure>
          <div className="grid gap-1.5">
            <p className="text-xl font-medium">Private doesn&rsquo;t mean unprovable.</p>
            <p className="text-sm leading-relaxed text-carbon/75">Your offers stay confidential before closure. Your receipts give you a record to keep.</p>
          </div>
        </aside>

        <main className="w-full bg-paper px-5 py-8 sm:mx-auto sm:max-w-[500px] sm:px-10 sm:py-9 lg:has-[[data-auth-dense]]:py-7">
          <div className="w-full">{children}</div>
        </main>
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-2 px-4 py-4 text-sm text-muted-foreground sm:px-8 lg:px-16 lg:group-has-[[data-auth-dense]]/auth:py-3">
        <span>© {new Date().getFullYear()} AURELOT</span>
        <span>Public auctions are always open to browse.</span>
      </footer>
    </div>
  );
}
