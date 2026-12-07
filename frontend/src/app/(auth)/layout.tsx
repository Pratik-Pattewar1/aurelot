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
    <div className="flex min-h-svh flex-col bg-stone">
      <header className="flex items-center justify-between gap-4 px-4 py-5 sm:px-8 lg:px-16 lg:py-8">
        <Brand className="[&_svg]:h-9 sm:[&_svg]:h-11" />
        <Link href="/marketplace" className="inline-flex items-center gap-1.5 text-[15px] text-oxblood hover:underline">
          <ArrowLeft className="size-4" aria-hidden /> Browse auctions
        </Link>
      </header>

      <div className="grid flex-1 gap-10 px-0 sm:px-8 lg:grid-cols-[minmax(0,400px)_minmax(0,752px)] lg:justify-between lg:gap-12 lg:pl-16 lg:pr-16 xl:pr-16">
        <aside className="hidden content-start gap-7 pt-14 lg:grid">
          <AuthHeadline />
          <p className="text-[17px] leading-relaxed text-carbon/80">
            A sealed-bid auction marketplace.<br />Browse freely. Sign in when you’re ready to bid.
          </p>
          <figure className="grid gap-4">
            <div className="relative aspect-[400/316] overflow-hidden bg-plinth">
              <Image src="/brand/featured-lot-bentwood-lounge-chair.webp" alt="Illustrative bentwood lounge chair" fill sizes="400px" className="object-cover" />
            </div>
            <figcaption className="text-sm text-muted-foreground">Illustrative object · Not a live auction</figcaption>
          </figure>
          <div className="grid gap-3">
            <p className="text-2xl font-medium">Private doesn&rsquo;t mean unprovable.</p>
            <p className="text-[15px] leading-relaxed text-carbon/75">Your offers stay confidential before closure. Your receipts give you a record to keep.</p>
          </div>
        </aside>

        <main className="bg-paper px-5 py-10 sm:px-10 sm:py-12 lg:px-28">
          <div className="mx-auto w-full max-w-[528px]">{children}</div>
        </main>
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-2 px-4 py-6 text-sm text-muted-foreground sm:px-8 lg:px-16">
        <span>© {new Date().getFullYear()} AURELOT</span>
        <span>Public auctions are always open to browse.</span>
      </footer>
    </div>
  );
}
