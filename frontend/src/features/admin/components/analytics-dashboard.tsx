"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { authedApi } from "@/lib/api/browser";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

interface Analytics {
  auctions: Record<"total" | "published" | "draft" | "scheduled" | "live" | "closing" | "closed" | "cancelled", number>;
  participation: { sealed_bids: number; distinct_bidders: number; avg_bidders_per_auction_with_bids: number; revisions: number };
  completion: { closed: number; sold: number; reserve_not_met: number; no_bids: number; no_valid_bids: number; sell_through_rate: number | null };
  revenue: { total: number; avg_clearing_price: number; avg_clearing_vs_start: number; currency: string };
  categories: { category: string; published: number; live: number; closed: number; sold: number; revenue: number; sealed_bids_closed: number }[];
  top_auctions: { id: string; title: string; category: string; starting_price: number; clearing_price: number; total_bids: number }[];
  activity_14d: { day: string; events: number }[];
  integrity: { last_run: string | null; pairs_analysed?: number; open_high: number; open_medium: number };
}
interface Report {
  headline: string; highlights: string[]; concerns: string[]; recommendations: string[];
  source: "gemini" | "template"; model: string | null; cached: boolean; fallback_reason: string | null;
}

const dayLabel = (iso: string) => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" }).format(new Date(iso));

export function AnalyticsDashboard() {
  const q = useQuery({ queryKey: ["admin", "analytics"], queryFn: () => authedApi<Analytics>("/admin/analytics") });
  if (q.isPending) return <div className="grid gap-4"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const a = q.data;
  const integrityAlert = a.integrity.open_high + a.integrity.open_medium;

  return (
    <div className="grid gap-6">
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Tile label="Published auctions" value={a.auctions.published} sub={`${a.auctions.draft} draft${a.auctions.draft === 1 ? "" : "s"}`} />
        <Tile label="Live now" value={a.auctions.live} sub={`${a.auctions.scheduled} upcoming`} />
        <Tile label="Sealed bids" value={a.participation.sealed_bids} sub={`${a.participation.distinct_bidders} bidder${a.participation.distinct_bidders === 1 ? "" : "s"} · ${a.participation.revisions} revision${a.participation.revisions === 1 ? "" : "s"}`} />
        <Tile label="Sell-through" value={a.completion.sell_through_rate === null ? "–" : `${Math.round(a.completion.sell_through_rate * 100)}%`}
              sub={`${a.completion.sold} of ${a.completion.closed} closed`} />
        <Tile label="Raised" value={formatMoney(a.revenue.total)} sub={a.revenue.avg_clearing_vs_start ? `${a.revenue.avg_clearing_vs_start}× start price avg` : "after closure only"} />
        <div className="grid gap-0.5 rounded-sm bg-paper p-4 border border-plinth">
          <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">Integrity</dt>
          <dd className="flex items-center gap-1.5 font-heading text-3xl">
            {integrityAlert > 0 ? <AlertTriangle className="size-5 text-destructive" aria-hidden /> : <ShieldCheck className="size-5 text-success" aria-hidden />}
            {integrityAlert}
          </dd>
          <dd className="text-xs text-muted-foreground">
            {a.integrity.last_run ? <Link href="/admin/integrity" className="underline-offset-2 hover:underline">{integrityAlert > 0 ? "flags to review" : "no open flags"}</Link> : "not run yet"}
          </dd>
        </div>
      </dl>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Auctions by status">
          <HBars rows={(["live", "scheduled", "closing", "closed", "cancelled", "draft"] as const).map((k) => ({ label: k[0].toUpperCase() + k.slice(1), value: a.auctions[k] }))} />
        </Card>
        <Card title="Closed auctions by outcome">
          {a.completion.closed === 0 ? <p className="text-sm text-muted-foreground">No auctions have closed yet.</p> : (
            <HBars rows={[
              { label: "Sold", value: a.completion.sold }, { label: "Reserve not met", value: a.completion.reserve_not_met },
              { label: "No bids", value: a.completion.no_bids }, { label: "No valid bids", value: a.completion.no_valid_bids },
            ]} />
          )}
        </Card>
      </div>

      <Card title="Bidding activity · last 14 days" note="Sealed-bid submissions and revisions (counts only)">
        <ColumnChart data={a.activity_14d} />
      </Card>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card title="By category">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-sm">
              <thead className="border-b border-carbon/30 text-left font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground">
                <tr><th className="py-2 font-normal">Category</th><th className="py-2 text-right font-normal">Published</th><th className="py-2 text-right font-normal">Live</th>
                    <th className="py-2 text-right font-normal">Closed</th><th className="py-2 text-right font-normal">Sold</th><th className="py-2 text-right font-normal">Raised</th></tr>
              </thead>
              <tbody className="divide-y divide-plinth">
                {a.categories.map((c) => (
                  <tr key={c.category}><td className="py-2">{c.category}</td><td className="py-2 text-right tabular-nums">{c.published}</td>
                    <td className="py-2 text-right tabular-nums">{c.live}</td><td className="py-2 text-right tabular-nums">{c.closed}</td>
                    <td className="py-2 text-right tabular-nums">{c.sold}</td><td className="py-2 text-right tabular-nums">{formatMoney(c.revenue)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card title="Top results" note="Revealed after closure">
          {a.top_auctions.length === 0 ? <p className="text-sm text-muted-foreground">No auction has sold yet.</p> : (
            <ol className="grid gap-2 text-sm">
              {a.top_auctions.map((t) => (
                <li key={t.id} className="flex items-baseline justify-between gap-3">
                  <Link href={`/admin/auctions/${t.id}`} className="min-w-0 truncate hover:underline">{t.title}</Link>
                  <span className="shrink-0 tabular-nums">{formatMoney(t.clearing_price)} <span className="text-xs text-muted-foreground">· {t.total_bids} bids</span></span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      <AiReport />
    </div>
  );
}

function Tile({ label, value, sub }: { label: string; value: string | number; sub: string }) {
  return (
    <div className="grid content-start gap-2 rounded-sm border border-plinth bg-paper p-4">
      <dt className="font-mono text-xs text-muted-foreground">{label}</dt>
      <dd className="font-heading text-4xl tabular-nums">{value}</dd>
      <dd className="text-xs text-muted-foreground">{sub}</dd>
    </div>
  );
}

function Card({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="grid min-w-0 content-start gap-4 rounded-sm border border-plinth bg-paper p-5 sm:p-6">
      <div className="grid gap-1"><h2 className="text-2xl font-medium">{title}</h2>{note && <p className="text-sm text-muted-foreground">{note}</p>}</div>
      {children}
    </section>
  );
}

/** Single-series horizontal bars: one hue, direct value labels, hover tooltip via title. */
function HBars({ rows }: { rows: { label: string; value: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid gap-2.5">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[110px_minmax(0,1fr)_40px] items-center gap-3 text-sm" title={`${r.label}: ${r.value}`}>
          <span className="truncate text-muted-foreground">{r.label}</span>
          <span className="h-3 rounded-r bg-stone" aria-hidden>
            <span className="block h-full rounded-r bg-primary transition-[width]" style={{ width: `${(r.value / max) * 100}%`, minWidth: r.value ? 4 : 0 }} />
          </span>
          <span className="text-right tabular-nums">{r.value}</span>
        </li>
      ))}
    </ul>
  );
}

/** Single-series column chart with recessive baseline, first/last date labels and a data table. */
function ColumnChart({ data }: { data: { day: string; events: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.events));
  const total = data.reduce((s, d) => s + d.events, 0);
  return (
    <div className="grid gap-2">
      <div className="flex h-40 items-end gap-1.5 border-b border-border" role="img"
           aria-label={`${total} bidding events over the last 14 days`}>
        {data.map((d) => (
          <div key={d.day} className="group relative flex h-full flex-1 items-end" title={`${dayLabel(d.day)}: ${d.events}`}>
            <div className={cn("w-full rounded-t bg-primary", d.events === 0 && "bg-transparent")}
                 style={{ height: `${(d.events / max) * 100}%`, minHeight: d.events ? 4 : 0 }} />
            <span className="pointer-events-none absolute -top-6 left-1/2 hidden -translate-x-1/2 rounded bg-foreground px-1.5 py-0.5 text-[11px] text-background group-hover:block">
              {d.events}
            </span>
          </div>
        ))}
      </div>
      <div className="flex justify-between text-xs text-muted-foreground"><span>{dayLabel(data[0]?.day ?? "")}</span><span>{total} event{total === 1 ? "" : "s"}</span><span>{dayLabel(data.at(-1)?.day ?? "")}</span></div>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted-foreground">Show data</summary>
        <table className="mt-2 w-full max-w-xs"><tbody>
          {data.map((d) => <tr key={d.day}><td className="py-0.5">{dayLabel(d.day)}</td><td className="py-0.5 text-right tabular-nums">{d.events}</td></tr>)}
        </tbody></table>
      </details>
    </div>
  );
}

function AiReport() {
  const gen = useMutation({ mutationFn: () => authedApi<Report>("/admin/analytics/report", { method: "POST" }) });
  const r = gen.data;
  return (
    <Card title="AI summary" note="Numbers are computed by the platform; AI only writes the summary, using aggregated figures (no names, no bids).">
      <div>
        <Button onClick={() => gen.mutate()} disabled={gen.isPending}>
          {gen.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Sparkles aria-hidden />} {r ? "Regenerate" : "Generate summary"}
        </Button>
      </div>
      {gen.error && <p className="text-sm text-destructive">Could not generate the summary.</p>}
      {r && (
        <div className="grid gap-3 text-sm" aria-live="polite">
          <span className="w-fit rounded-sm bg-stone px-2 py-0.5 text-xs">
            {r.source === "gemini" ? `AI · ${r.model}${r.cached ? " · cached" : ""}` : `Template (AI unavailable: ${r.fallback_reason})`}
          </span>
          <p className="font-heading text-xl">{r.headline}</p>
          {[["Highlights", r.highlights], ["Needs attention", r.concerns], ["Suggestions", r.recommendations]].map(([title, items]) =>
            (items as string[]).length > 0 && (
              <div key={title as string}>
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{title as string}</p>
                <ul className="mt-1 list-disc space-y-1 pl-5">{(items as string[]).map((t) => <li key={t}>{t}</li>)}</ul>
              </div>
            ))}
        </div>
      )}
    </Card>
  );
}
