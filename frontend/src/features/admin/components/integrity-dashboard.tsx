"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Info, Loader2, Play, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { authedApi } from "@/lib/api/browser";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

type Risk = "low" | "medium" | "high";
interface Indicator { code: string; weight: number; explanation: string; benign_explanation: string }
interface Flag {
  id: string; subject_label: string; risk_level: Risk; anomaly_score: number; indicators: Indicator[];
  review_status: "open" | "dismissed" | "needs_follow_up"; resolution_note: string | null; reviewed_at: string | null;
  auction_title: string | null; auction_status: string | null;
}
interface Graph { nodes: { id: string; risk: Risk }[]; edges: { source: string; target: string; weight: number; kinds: string[] }[]; clusters: string[][] }
interface Run {
  id: string; synthetic: boolean; model_version: string; ran_at: string; samples: number; flagged: number;
  metrics: Record<string, number | string | boolean | null>; graph: Graph;
}

const RISK = {
  high: "bg-destructive/10 text-destructive ring-destructive/25",
  medium: "bg-brass/15 text-brass-foreground ring-brass/30 dark:text-brass",
  low: "bg-muted text-muted-foreground ring-border",
} as const;
const EDGE_COLOUR: Record<string, string> = { shared_device: "var(--destructive)", shared_network: "var(--brass)", frequent_copartner: "var(--muted-foreground)" };

export function IntegrityDashboard() {
  const [synthetic, setSynthetic] = useState(false);
  const qc = useQueryClient();
  const key = ["admin", "integrity", synthetic];
  const latest = useQuery({
    queryKey: key,
    queryFn: () => authedApi<{ run: Run | null; flags: Flag[] }>(`/admin/ai/integrity/latest?synthetic=${synthetic}`),
  });
  const run = useMutation({
    mutationFn: () => authedApi<{ run: Run; flags: Flag[] }>("/admin/ai/integrity/runs", { method: "POST", body: JSON.stringify({ synthetic }) }),
    onSuccess: (data) => { qc.setQueryData(key, data); toast.success("Analysis complete"); },
    onError: () => toast.error("Analysis failed"),
  });

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label="Data source" className="inline-flex rounded-full bg-muted p-1">
          {[false, true].map((syn) => (
            <button key={String(syn)} role="tab" aria-selected={synthetic === syn} onClick={() => setSynthetic(syn)}
                    className={cn("inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-sm text-muted-foreground",
                                  synthetic === syn && "bg-background font-medium text-foreground shadow-sm")}>
              {syn ? <><FlaskConical className="size-3.5" aria-hidden /> Synthetic demo</> : "Live activity"}
            </button>
          ))}
        </div>
        <Button onClick={() => run.mutate()} disabled={run.isPending}>
          {run.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Play aria-hidden />} Run analysis
        </Button>
      </div>

      {synthetic && (
        <p className="flex items-start gap-2 rounded-xl bg-brass/10 p-3 text-sm ring-1 ring-brass/25">
          <FlaskConical className="mt-0.5 size-4 shrink-0 text-brass" aria-hidden />
          Synthetic demonstration data: invented bidders and auctions with planted suspicious patterns (a shill ring, a bot)
          and a legitimate last-minute bidder. Used to measure the model. No real user is involved.
        </p>
      )}

      {latest.isPending ? <Skeleton className="h-64 rounded-2xl" /> : latest.error ? <ErrorState error={latest.error} onRetry={() => latest.refetch()} /> :
        !latest.data.run ? <EmptyState title="No analysis yet" description="Run the analysis to score recent bidding activity." /> : (
          <>
            <ModelCard run={latest.data.run} />
            <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
              <FlagList flags={latest.data.flags} queryKey={key} />
              <RelationshipGraph graph={latest.data.run.graph} />
            </div>
          </>
        )}
    </div>
  );
}

function ModelCard({ run }: { run: Run }) {
  const m = run.metrics;
  const metric = (label: string, value: unknown) => value === undefined || value === null ? null : (
    <div className="rounded-xl bg-muted/50 px-3 py-2"><dt className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</dt><dd className="font-heading text-2xl tabular-nums">{String(value)}</dd></div>
  );
  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-heading text-2xl">Analysis {run.synthetic && <span className="text-base text-brass">(synthetic)</span>}</h2>
        <p className="text-xs text-muted-foreground">{run.model_version} · {formatDateTime(run.ran_at)}</p>
      </div>
      <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {metric("Bidder-auction pairs", run.samples)}
        {metric("Flagged for review", run.flagged)}
        {metric("ROC-AUC", m.roc_auc_anomaly_score)}
        {metric("Precision (high)", m.precision_high)}
        {metric("Recall (high)", m.recall_high)}
        {metric("Recall (any flag)", m.recall_flagged)}
        {metric("Precision (any flag)", m.precision_flagged)}
        {metric("Legit sniper flagged high", m.legitimate_sniper_marked_high)}
      </dl>
      <div className="flex items-start gap-2 text-xs text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        <p>
          Isolation Forest (unsupervised ML) scores how unusual each bidder&apos;s activity is; transparent rules explain why.
          Uses only timing, revisions, account age, participation and anonymised device/network fingerprints, never bid amounts.
          {m.note ? ` ${m.note}` : ""} Metrics are measured on synthetic data we designed, so they are optimistic. Flags are prompts for review, not findings of fraud.
        </p>
      </div>
    </section>
  );
}

function FlagList({ flags, queryKey }: { flags: Flag[]; queryKey: unknown[] }) {
  if (flags.length === 0) return <EmptyState title="Nothing flagged" description="No bidder activity stood out in this analysis." />;
  return (
    <section className="grid content-start gap-3" aria-label="Flags">
      {flags.slice(0, 40).map((f) => <FlagCard key={f.id} flag={f} queryKey={queryKey} />)}
    </section>
  );
}

function FlagCard({ flag, queryKey }: { flag: Flag; queryKey: unknown[] }) {
  const qc = useQueryClient();
  const [note, setNote] = useState(flag.resolution_note ?? "");
  const review = useMutation({
    mutationFn: (status: Flag["review_status"]) => authedApi(`/admin/ai/integrity/flags/${flag.id}`, {
      method: "PATCH", body: JSON.stringify({ review_status: status, resolution_note: note || null }),
    }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey }); toast.success("Review saved"); },
  });
  return (
    <article className="grid gap-3 rounded-2xl bg-card p-5 ring-1 ring-foreground/10">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-medium">{flag.subject_label}</p>
          {flag.auction_title && <p className="truncate text-xs text-muted-foreground">{flag.auction_title} · {flag.auction_status}</p>}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs tabular-nums text-muted-foreground">anomaly {Math.round(flag.anomaly_score * 100)}%</span>
          <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", RISK[flag.risk_level])}>{flag.risk_level}</span>
        </div>
      </div>
      {flag.indicators.length > 0 ? (
        <ul className="grid gap-1.5 text-sm">
          {flag.indicators.map((i) => (
            <li key={i.code} className="grid gap-0.5">
              <span className="flex items-start gap-1.5"><ShieldAlert className="mt-0.5 size-3.5 shrink-0 text-brass" aria-hidden />{i.explanation}</span>
              <span className="pl-5 text-xs text-muted-foreground">Possible innocent reason: {i.benign_explanation}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-muted-foreground">Unusual activity pattern overall (no single rule triggered).</p>}
      <div className="grid gap-2 border-t pt-3">
        <Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000}
                  placeholder="Review note (optional)" aria-label="Review note" />
        <div className="flex flex-wrap items-center gap-2">
          {(["dismissed", "needs_follow_up", "open"] as const).map((s) => (
            <Button key={s} size="sm" variant={flag.review_status === s ? "default" : "outline"} disabled={review.isPending}
                    onClick={() => review.mutate(s)}>
              {s === "dismissed" ? "Dismiss" : s === "needs_follow_up" ? "Needs follow-up" : "Reopen"}
            </Button>
          ))}
          <span className="text-xs text-muted-foreground">Status: {flag.review_status.replace(/_/g, " ")}</span>
        </div>
      </div>
    </article>
  );
}

function RelationshipGraph({ graph }: { graph: Graph }) {
  const inClusters = new Set(graph.clusters.flat());
  const nodes = graph.nodes.filter((n) => inClusters.has(n.id)).slice(0, 36);
  const ids = new Set(nodes.map((n) => n.id));
  const edges = graph.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
  const size = 360, r = 140, c = size / 2;
  const pos = new Map(nodes.map((n, i) => [n.id, {
    x: c + r * Math.cos((2 * Math.PI * i) / Math.max(nodes.length, 1) - Math.PI / 2),
    y: c + r * Math.sin((2 * Math.PI * i) / Math.max(nodes.length, 1) - Math.PI / 2),
  }]));
  return (
    <section className="grid content-start gap-3 rounded-2xl bg-card p-5 ring-1 ring-foreground/10" aria-labelledby="graph-title">
      <h2 id="graph-title" className="font-heading text-xl">Relationships</h2>
      {nodes.length === 0 ? <p className="text-sm text-muted-foreground">No linked accounts found.</p> : (
        <>
          <svg viewBox={`0 0 ${size} ${size}`} className="w-full" role="img"
               aria-label={`${graph.clusters.length} groups of linked accounts`}>
            {edges.map((e) => {
              const a = pos.get(e.source)!, b = pos.get(e.target)!;
              const kind = e.kinds.includes("shared_device") ? "shared_device" : e.kinds.includes("shared_network") ? "shared_network" : "frequent_copartner";
              return <line key={e.source + e.target} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={EDGE_COLOUR[kind]}
                           strokeOpacity={0.7} strokeWidth={Math.min(1 + e.weight / 4, 5)} />;
            })}
            {nodes.map((n) => {
              const p = pos.get(n.id)!;
              return (
                <g key={n.id}>
                  <circle cx={p.x} cy={p.y} r={7} fill={n.risk === "high" ? "var(--destructive)" : n.risk === "medium" ? "var(--brass)" : "var(--muted-foreground)"} />
                  <title>{`${n.id} (${n.risk})`}</title>
                </g>
              );
            })}
          </svg>
          <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground">
            <li className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-destructive" /> shared device</li>
            <li className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-brass" /> shared network</li>
            <li className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-muted-foreground" /> often bid together</li>
          </ul>
          <ol className="grid gap-1 text-xs">
            {graph.clusters.slice(0, 5).map((c, i) => <li key={i} className="break-words"><strong>Group {i + 1}:</strong> {c.join(", ")}</li>)}
          </ol>
        </>
      )}
    </section>
  );
}
