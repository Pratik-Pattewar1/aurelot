import { EyeOff, FileLock2, Gavel } from "lucide-react";

import { Brand } from "@/components/brand";

const POINTS = [
  { icon: EyeOff, text: "No one sees your offer, not other bidders and not administrators." },
  { icon: FileLock2, text: "Every bid is sealed with a cryptographic receipt you can verify later." },
  { icon: Gavel, text: "The winner is chosen automatically and deterministically at close." },
];

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-primary text-primary-foreground lg:flex lg:flex-col lg:justify-between lg:p-12 dark:bg-card dark:text-card-foreground">
        <div
          aria-hidden
          className="absolute -right-24 -top-24 size-[28rem] rounded-full bg-brass/20 blur-3xl"
        />
        <Brand className="relative" />
        <div className="relative grid max-w-md gap-8">
          <h2 className="font-heading text-5xl leading-[1.05]">
            Bid with confidence.
            <br />
            <span className="text-brass">Reveal at the gavel.</span>
          </h2>
          <ul className="grid gap-4">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex gap-3 text-sm opacity-90">
                <Icon className="mt-0.5 size-4 shrink-0 text-brass" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs opacity-60">Real-Time Silent Bid Network</p>
      </aside>

      <main className="flex flex-col items-center justify-center px-4 py-12 sm:px-8">
        <div className="mb-10 lg:hidden">
          <Brand />
        </div>
        <div className="w-full max-w-sm">{children}</div>
      </main>
    </div>
  );
}
