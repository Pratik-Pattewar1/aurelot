import type { Metadata } from "next";

import { OwnerOnly } from "@/features/admin/components/owner-only";
import { OwnerDashboard } from "@/features/owner/owner-dashboard";

export const metadata: Metadata = { title: "Owner console" };

/* Figma 08 "Owner Dashboard": Stone page, Platform console rail and report sections. */
export default async function OwnerPage({ searchParams }: { searchParams: Promise<{ section?: string | string[] }> }) {
  // Optional deep link (e.g. from an AI quota notification): /owner?section=quotas. Unknown values fall back to Overview.
  const { section } = await searchParams;
  return (
    <OwnerOnly next="/owner">
      <div className="flex-1 bg-stone">
        <div className="page-container py-8 sm:py-10"><OwnerDashboard initialSection={typeof section === "string" ? section : undefined} /></div>
      </div>
    </OwnerOnly>
  );
}
