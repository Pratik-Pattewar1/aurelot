"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { toast } from "sonner";

import { ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { type DeliveryOverview, errorText, MODE_TEXT, templateLabel } from "./email-delivery-text";

const TILES: { key: keyof DeliveryOverview["by_status"]; label: string; sub: string }[] = [
  { key: "sent", label: "Sent", sub: "Accepted by the provider (or logged)" },
  { key: "queued", label: "Queued", sub: "Waiting for the worker" },
  { key: "failed_retrying", label: "Retrying", sub: "Will retry with backoff" },
  { key: "dead", label: "Failed", sub: "Gave up; can be retried" },
  { key: "skipped", label: "Skipped", sub: "Preference or account state" },
  { key: "cancelled", label: "Cancelled", sub: "Account changed before sending" },
];

const n = (v: number) => v.toLocaleString("en-IN");

export function EmailDelivery() {
  const qc = useQueryClient();
  const { data, error, isPending, refetch, isFetching } = useQuery({
    queryKey: ["owner", "email-delivery"], queryFn: () => authedApi<DeliveryOverview>("/owner/email-delivery?days=30"),
    refetchInterval: 60_000,
  });
  const retry = useMutation({
    mutationFn: (id: string) => authedApi(`/owner/email-delivery/${id}/retry`, { method: "POST" }),
    onSuccess: () => { toast.success("Email queued again"); void qc.invalidateQueries({ queryKey: ["owner", "email-delivery"] }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not retry this email"),
  });

  if (isPending) return <Skeleton className="h-96 rounded-sm" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;

  return (
    <div className="grid gap-5" aria-busy={isFetching}>
      <p className={cn("border p-3 text-sm", data.mode === "live" ? "border-plinth" : "border-oxblood/40 bg-stone/60")}>
        <span className="font-mono text-xs uppercase tracking-wider">Mode: {data.mode}</span>
        <span className="mt-1 block">{MODE_TEXT[data.mode]}</span>
      </p>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {TILES.map((t) => (
          <div key={t.key} className="grid content-start gap-2 border border-plinth p-4">
            <dt className="font-mono text-xs text-muted-foreground">{t.label}</dt>
            <dd className={cn("font-heading text-4xl tabular-nums", t.key === "dead" && data.by_status.dead > 0 && "text-destructive")}>
              {n(data.by_status[t.key])}
            </dd>
            <dd className="text-xs text-muted-foreground">{t.sub}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted-foreground">Last {data.range_days} days. Addresses and email content are never shown here.</p>

      <div className="grid gap-3">
        <h3 className="text-xl font-medium">Failed emails</h3>
        {data.problems.length === 0 ? (
          <p className="border border-plinth p-4 text-sm text-muted-foreground">No failed emails. Everything due has been delivered or logged.</p>
        ) : (
          <ul className="grid gap-2" aria-label="Failed emails">
            {data.problems.map((p) => (
              <li key={p.id} className="grid gap-3 border border-plinth p-4 sm:grid-cols-[1fr_auto] sm:items-center">
                <div className="grid gap-1 text-sm">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{templateLabel(p.template)}</span>
                    <span className={cn("border px-1.5 py-0.5 font-mono text-[11px] uppercase",
                      p.status === "dead" ? "border-destructive text-destructive" : "border-plinth text-muted-foreground")}>
                      {p.status === "dead" ? "Failed" : "Retrying"}
                    </span>
                  </p>
                  <p className="text-muted-foreground">
                    {errorText(p.last_error)} · {p.attempts} {p.attempts === 1 ? "attempt" : "attempts"} · created {formatDateTime(p.created_at)}
                    {p.status === "failed_retrying" && <> · next try {formatDateTime(p.next_attempt_at)}</>}
                  </p>
                </div>
                <Button variant="outline" size="sm" onClick={() => retry.mutate(p.id)}
                        disabled={retry.isPending && retry.variables === p.id}
                        aria-label={`Retry ${templateLabel(p.template)} email created ${formatDateTime(p.created_at)}`}>
                  <RotateCcw aria-hidden className="size-4" />Retry now
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="grid gap-3">
        <h3 className="text-xl font-medium">By template</h3>
        {data.by_template.length === 0 ? (
          <p className="border border-plinth p-4 text-sm text-muted-foreground">No emails in this period yet.</p>
        ) : (
          <div className="overflow-x-auto border border-plinth">
            <table className="w-full min-w-[420px] text-sm">
              <caption className="sr-only">Emails per template in the last {data.range_days} days</caption>
              <thead className="bg-stone/60 text-left font-mono text-xs text-muted-foreground">
                <tr><th scope="col" className="p-3 font-normal">Template</th><th scope="col" className="p-3 text-right font-normal">Total</th>
                  <th scope="col" className="p-3 text-right font-normal">Sent</th><th scope="col" className="p-3 text-right font-normal">Failing</th></tr>
              </thead>
              <tbody>
                {data.by_template.map((t) => (
                  <tr key={t.template} className="border-t border-plinth">
                    <th scope="row" className="p-3 text-left font-normal">{templateLabel(t.template)}</th>
                    <td className="p-3 text-right tabular-nums">{n(t.total)}</td>
                    <td className="p-3 text-right tabular-nums">{n(t.sent)}</td>
                    <td className={cn("p-3 text-right tabular-nums", t.failing > 0 && "text-destructive")}>{n(t.failing)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
