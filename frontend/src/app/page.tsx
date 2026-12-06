import { ArrowRight, EyeOff, FileLock2, Gavel } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { Brand } from "@/components/brand";
import { buttonVariants } from "@/components/ui/button";
import { DeletedNotice } from "@/features/landing/deleted-notice";
import { cn } from "@/lib/utils";

const STEPS = [
  {
    icon: FileLock2,
    title: "Seal",
    body: "Your browser commits to your bid and you keep a cryptographic receipt. The amount is stored encrypted.",
  },
  {
    icon: EyeOff,
    title: "Wait in silence",
    body: "No live leaderboard, no visible highest bid. Revise your sealed bid any time before the close.",
  },
  {
    icon: Gavel,
    title: "Reveal",
    body: "At the deadline the server unseals every bid, verifies each receipt and names the winner deterministically.",
  },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-6 sm:px-6">
        <Brand />
        <nav className="flex items-center gap-2">
          <Link href="/login" className={buttonVariants({ variant: "ghost" })}>
            Sign in
          </Link>
          <Link href="/register" className={buttonVariants()}>
            Get started
          </Link>
        </nav>
      </header>
      <Suspense>
        <DeletedNotice />
      </Suspense>

      <main className="mx-auto grid w-full max-w-6xl flex-1 content-center gap-20 px-4 py-16 sm:px-6">
        <section className="grid max-w-3xl gap-6">
          <p className="text-sm font-medium uppercase tracking-[0.25em] text-brass">Sealed-bid auctions</p>
          <h1 className="font-heading text-5xl leading-[1.02] tracking-tight sm:text-7xl">
            Every offer stays sealed until the gavel falls.
          </h1>
          <p className="max-w-xl text-lg text-muted-foreground">
            A silent auction network for charity events and private sales. Bid privately, verify that your
            bid was counted, and let the system pick the winner fairly.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/register" className={cn(buttonVariants({ size: "lg" }), "h-11 px-5")}>
              Create an account <ArrowRight aria-hidden />
            </Link>
            <Link href="/marketplace" className={cn(buttonVariants({ size: "lg", variant: "outline" }), "h-11 px-5")}>
              Browse auctions
            </Link>
          </div>
        </section>

        <ol className="grid gap-px overflow-hidden rounded-2xl bg-border ring-1 ring-border md:grid-cols-3">
          {STEPS.map(({ icon: Icon, title, body }, i) => (
            <li key={title} className="grid gap-3 bg-card p-8">
              <div className="flex items-center gap-3">
                <span className="font-heading text-3xl text-brass">0{i + 1}</span>
                <Icon className="size-5 text-muted-foreground" aria-hidden />
              </div>
              <h2 className="text-lg font-semibold">{title}</h2>
              <p className="text-sm leading-relaxed text-muted-foreground">{body}</p>
            </li>
          ))}
        </ol>
      </main>

      <footer className="mx-auto w-full max-w-6xl px-4 py-8 text-xs text-muted-foreground sm:px-6">
        Real-Time Silent Bid Network
      </footer>
    </div>
  );
}
