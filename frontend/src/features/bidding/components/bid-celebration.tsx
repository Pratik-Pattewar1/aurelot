"use client";

import {
  AlertDialog, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

export type CelebrationKind = "submitted" | "revised" | "resubmitted";

const COPY: Record<CelebrationKind, { title: string; body: string }> = {
  submitted: {
    title: "Congratulations! Your bid has been successfully submitted.",
    body: "Your sealed bid has been securely recorded. You can access your bid receipt from your dashboard.",
  },
  revised: {
    title: "Your bid has been successfully updated!",
    body: "Your latest sealed-bid revision has been securely recorded.",
  },
  resubmitted: {
    title: "Your new sealed bid has been recorded.",
    body: "It replaces your withdrawn bid. Your earlier receipts and history remain available.",
  },
};

// Deterministic confetti layout (no randomness between renders): x offset %, delay s, colour, rotation.
const CONFETTI = Array.from({ length: 16 }, (_, i) => ({
  x: (i * 37) % 100,
  delay: (i % 6) * 0.08,
  colour: ["var(--oxblood)", "#DA4C25", "#ffffff", "var(--live)"][i % 4],
  rotate: (i * 53) % 360,
  drift: ((i * 29) % 40) - 20,
}));

/**
 * Celebration shown ONLY after the backend has confirmed and stored a new sealed-bid
 * commitment (the caller guarantees this). Golden circle, white tick drawn on, light confetti
 * and two small party-popper bursts. Reduced-motion users get the static tick, no particles.
 */
export function BidCelebration({ kind, onClose, onViewReceipt }: {
  kind: CelebrationKind | null; onClose: () => void; onViewReceipt: () => void;
}) {
  const copy = kind ? COPY[kind] : null;
  return (
    <AlertDialog open={kind !== null} onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent className="overflow-hidden text-center sm:max-w-md" data-testid="bid-celebration">
        <div className="relative mx-auto grid h-36 w-full place-items-center" aria-hidden>
          <div className="celebrate-confetti pointer-events-none absolute inset-0">
            {CONFETTI.map((c, i) => (
              <span key={i} style={{
                left: `${c.x}%`, animationDelay: `${c.delay}s`, background: c.colour,
                ["--r" as string]: `${c.rotate}deg`, ["--dx" as string]: `${c.drift}px`,
              }} />
            ))}
          </div>
          <span className="celebrate-popper celebrate-popper-left" />
          <span className="celebrate-popper celebrate-popper-right" />
          <svg viewBox="0 0 96 96" className="celebrate-badge relative size-24 drop-shadow-md">
            <circle cx="48" cy="48" r="44" fill="var(--brass)" />
            <circle cx="48" cy="48" r="44" fill="none" stroke="#ffffff" strokeOpacity="0.35" strokeWidth="2" />
            <path className="celebrate-tick" d="M29 49 L42 62 L68 35" fill="none" stroke="#ffffff"
                  strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
        <AlertDialogHeader className="items-center text-center sm:text-center">
          <AlertDialogTitle className="font-heading text-2xl leading-tight">{copy?.title}</AlertDialogTitle>
          <AlertDialogDescription>{copy?.body}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter className="sm:justify-center">
          <Button variant="outline" onClick={onViewReceipt}>View Receipt</Button>
          <Button onClick={onClose} autoFocus>Done</Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
