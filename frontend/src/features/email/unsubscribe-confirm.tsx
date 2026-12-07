"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import Link from "next/link";

import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, ApiError } from "@/lib/api/client";

interface Described { category: string; label: string }

/** Opening the page changes nothing (link scanners prefetch email links); only the button unsubscribes. */
export function UnsubscribeConfirm({ token }: { token: string }) {
  const described = useQuery({
    queryKey: ["email-unsubscribe", token],
    queryFn: () => apiFetch<Described>(`/email/unsubscribe?token=${encodeURIComponent(token)}`),
    enabled: Boolean(token), retry: false,
  });
  const confirm = useMutation({
    mutationFn: () => apiFetch<Described & { unsubscribed: boolean }>("/email/unsubscribe", {
      method: "POST", body: JSON.stringify({ token }),
    }),
  });

  const invalid = !token || (described.error instanceof ApiError && described.error.status === 404);
  if (invalid) {
    return (
      <Panel title="This link is not valid">
        <p>The unsubscribe link is incomplete or has been changed. You can manage every optional email from your account.</p>
        <PreferencesLink />
      </Panel>
    );
  }
  if (described.isPending) return <Skeleton className="h-48 rounded-sm" />;
  if (described.error) {
    return (
      <Panel title="We could not load this link">
        <p>{described.error instanceof ApiError ? described.error.message : "Please try again in a moment."}</p>
        <Button variant="outline" onClick={() => described.refetch()}>Try again</Button>
      </Panel>
    );
  }
  const label = described.data.label.toLowerCase();
  if (confirm.isSuccess) {
    return (
      <Panel title="You are unsubscribed" icon>
        <p role="status">You will no longer receive {label} emails. Essential emails about your auctions and account still arrive.</p>
        <PreferencesLink text="Change this in Account settings" />
      </Panel>
    );
  }
  return (
    <Panel title={`Unsubscribe from ${label}?`}>
      <p>
        You will stop receiving {label} emails from AURELOT. Essential emails, such as auction results and account
        security messages, are not affected.
      </p>
      {confirm.isError && (
        <p role="alert" className="text-destructive">
          {confirm.error instanceof ApiError ? confirm.error.message : "Could not unsubscribe. Please try again."}
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => confirm.mutate()} disabled={confirm.isPending}>
          {confirm.isPending ? "Unsubscribing…" : "Unsubscribe"}
        </Button>
        <Link href="/" className={buttonVariants({ variant: "outline" })}>Keep these emails</Link>
      </div>
    </Panel>
  );
}

function Panel({ title, icon, children }: { title: string; icon?: boolean; children: React.ReactNode }) {
  return (
    <section className="grid gap-4 rounded-sm border border-plinth bg-paper p-6 text-sm leading-relaxed sm:p-8">
      <h2 className="flex items-center gap-2 font-heading text-2xl">
        {icon && <CheckCircle2 aria-hidden className="size-6 text-success" />}{title}
      </h2>
      {children}
    </section>
  );
}

function PreferencesLink({ text = "Open email preferences" }: { text?: string }) {
  return <Link href="/account#email-preferences" className="font-medium text-oxblood underline underline-offset-4">{text}</Link>;
}
