import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { AccountPanel } from "@/features/auth/components/account-panel";
import { getServerMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "Account settings" };

export default async function AccountPage() {
  const me = await getServerMe();
  if (!me) redirect("/login?next=/account");
  return (
    <>
      <PageIntro
        crumbs={[{ label: "AURELOT", href: "/" }, { label: "Account" }]}
        title="Account settings"
        description="Your profile, email preferences and account controls."
      />
      <PageBody>
        <div className="max-w-3xl"><AccountPanel /></div>
      </PageBody>
    </>
  );
}
