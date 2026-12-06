import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacy notice" };

export default function PrivacyPage() {
  return (
    <main className="mx-auto grid max-w-2xl gap-6 px-4 py-12 text-sm leading-relaxed">
      <h1 className="font-heading text-4xl tracking-tight">Privacy notice</h1>
      <section className="grid gap-2">
        <h2 className="font-heading text-xl">Account data</h2>
        <p>We store your name, email address, account type (User or Admin), registration time and last sign-in time to run your account.</p>
      </section>
      <section className="grid gap-2">
        <h2 className="font-heading text-xl">Sign-up IP address and approximate location</h2>
        <p>
          When you create an account, our server records the IP address it observes on your first signed-in request (within
          two hours of registering), together with the registration time, and looks up an approximate city, region and
          country from it using the third-party service ipapi.co (only the IP address is sent). We never request GPS
          location or a street address, and an IP-based location is only approximate. If the lookup fails, the IP address
          is kept and no location is recorded. We use this information for security, account management and abuse
          prevention; it is visible only to the platform owner, never to other users or administrators. It is kept for as
          long as your account exists and is deleted with it.
        </p>
      </section>
      <section className="grid gap-2">
        <h2 className="font-heading text-xl">Browsing statistics</h2>
        <p>
          We count page views with a random identifier stored in your browser. It is not linked to your account, and no IP
          address is stored for page views. If your browser sends Do-Not-Track or Global Privacy Control, nothing is recorded.
        </p>
      </section>
      <section className="grid gap-2">
        <h2 className="font-heading text-xl">Sealed bids</h2>
        <p>Bids are encrypted and remain confidential, even from administrators and the owner, until an auction closes.</p>
      </section>
      <section className="grid gap-2">
        <h2 className="font-heading text-xl">Deleting your account</h2>
        <p>
          Users and Admins can delete their account under Account settings → Danger zone. Your name, email address,
          sign-in methods, sessions, registration IP address and location, and notifications are removed. If you placed bids
          or ran auctions, those records are kept under an anonymous ID, without your name or email, so that every
          participant&apos;s results stay verifiable. Deletion is not possible while one of your bids is in an auction that
          is still open or while you have scheduled or live auctions.
        </p>
      </section>
      <Link href="/marketplace" className="underline underline-offset-2">Back to the marketplace</Link>
    </main>
  );
}
