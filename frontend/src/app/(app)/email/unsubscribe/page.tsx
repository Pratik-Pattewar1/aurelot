import type { Metadata } from "next";

import { PageBody, PageIntro } from "@/components/layout/page-intro";
import { UnsubscribeConfirm } from "@/features/email/unsubscribe-confirm";

export const metadata: Metadata = { title: "Email preferences", robots: { index: false, follow: false } };

/** Public page (no sign-in needed): the signed token in the link identifies one optional category. */
export default async function UnsubscribePage({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return (
    <>
      <PageIntro
        crumbs={[{ label: "AURELOT", href: "/" }, { label: "Email preferences" }]}
        title="Email preferences"
        description="Manage optional emails from AURELOT."
      />
      <PageBody>
        <div className="max-w-2xl"><UnsubscribeConfirm token={typeof token === "string" ? token.slice(0, 300) : ""} /></div>
      </PageBody>
    </>
  );
}
