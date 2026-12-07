"use client";

import { Suspense } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { DangerZone } from "@/features/auth/components/danger-zone";
import { EmailPreferencesSection } from "@/features/email/email-preferences";
import { useMe } from "@/features/auth/hooks/use-me";
import { formatDateTime } from "@/lib/format";

const ROLE = { bidder: "User", admin: "Admin", owner: "Owner" } as const;

export function AccountPanel() {
  const { data: me, isPending } = useMe();
  if (isPending || !me) return <Skeleton className="h-40 rounded-sm" />;

  return (
    <div className="grid gap-6">
      <section className="grid gap-5 rounded-sm bg-paper p-6 border border-plinth">
        <dl className="grid gap-2 text-sm sm:grid-cols-[140px_1fr]">
          <dt className="text-muted-foreground">Name</dt><dd>{me.full_name || "—"}</dd>
          <dt className="text-muted-foreground">Email</dt><dd>{me.email}</dd>
          <dt className="text-muted-foreground">Account type</dt><dd>{ROLE[me.role]}</dd>
          <dt className="text-muted-foreground">Member since</dt><dd>{formatDateTime(me.created_at)}</dd>
        </dl>
      </section>
      <EmailPreferencesSection />
      {/* The single Owner never gets a self-service deletion option (FastAPI and the database refuse it too). */}
      {me.role !== "owner" && (
        <Suspense>
          <DangerZone email={me.email} />
        </Suspense>
      )}
    </div>
  );
}
