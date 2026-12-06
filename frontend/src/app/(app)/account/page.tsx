import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AccountPanel } from "@/features/auth/components/account-panel";
import { getServerMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "My account" };

export default async function AccountPage() {
  const me = await getServerMe();
  if (!me) redirect("/login?next=/account");
  return (
    <div className="grid max-w-2xl gap-8">
      <header className="grid gap-2">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">Account</p>
        <h1 className="font-heading text-4xl tracking-tight">Account settings</h1>
      </header>
      <AccountPanel />
    </div>
  );
}
