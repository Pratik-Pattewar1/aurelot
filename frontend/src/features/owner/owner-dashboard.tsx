"use client";

import { useQuery } from "@tanstack/react-query";
import { Bot, Clock, ExternalLink, Info } from "lucide-react";
import { useState } from "react";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { authedApi } from "@/lib/api/browser";
import { formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AccountDirectory } from "./accounts";
import { AdminActivity, AuditLog, QuotaMonitor, RegistrationStats } from "./sections";

interface Overview {
  range_days: number; include_demo: boolean; timezone: string; generated_at: string;
  traffic: {
    views: number; visitors: number; signed_in_views: number; peak_hour: number | null; tracking: string;
    daily: { day: string; views: number; visitors: number }[];
    hourly: { hour: number; views: number; bid_events: number }[];
    top_routes: { route: string; views: number; visitors: number }[];
    referrers: { referrer: string; views: number }[];
  };
  users: {
    total: number; bidders: number; admins: number; owners: number; new_in_range: number;
    active_7d: number; active_30d: number; bidders_active: number;
    daily: { day: string; registrations: number }[]; monthly: { month: string; registrations: number }[];
  };
  auctions: {
    total: number; draft: number; upcoming: number; live: number; closing: number; completed: number; cancelled: number;
    created_in_range: number; demo_listings: number;
    results_by_currency: { currency: string; successful: number; finalised: number; winning_value: number }[];
  };
  revenue: { available: boolean; reason: string };
  ai: {
    providers: {
      provider: string; role: string; configured: boolean; note?: string;
      models?: { model: string; position: number; state: string; price: { input_per_m: number; output_per_m: number } | null }[];
    }[];
    usage: {
      provider: string; model: string; requests: number; ok: number; cache_hits: number; throttled: number; errors: number;
      input_tokens: number; output_tokens: number; thinking_tokens: number; total_tokens: number;
      avg_latency_ms: number | null; estimated_cost_usd: number | null;
    }[];
    throttle_events: { occurred_at: string; model: string; status: string; retry_after_s: number | null; quota_id: string | null }[];
    pricing: { basis: string; source: string; checked: string; currency: string; billed_note: string };
    rate_limits: { limits_note: string; daily_reset_at: string; daily_reset_rule: string; source: string };
  };
}

const n = (v: number) => v.toLocaleString("en-IN");
const STATE: Record<string, { label: string; cls: string }> = {
  closed: { label: "Available", cls: "text-success" },
  open: { label: "Cooling down", cls: "text-brass-foreground dark:text-brass" },
  disabled: { label: "Unavailable to this key", cls: "text-destructive" },
};

const SECTIONS = [
  { id: "overview", label: "Platform Overview" }, { id: "traffic", label: "Traffic and Visitors" },
  { id: "users", label: "Registered Users" }, { id: "admins", label: "Registered Admins" },
  { id: "auctions", label: "Auction Activity" }, { id: "admin-activity", label: "Admin Activity" },
  { id: "ai", label: "AI Providers and Usage" }, { id: "quotas", label: "API Quota Monitoring" },
  { id: "suspensions", label: "Account Suspension" }, { id: "audit", label: "Activity and Audit Logs" },
] as const;
type SectionId = (typeof SECTIONS)[number]["id"];

function SectionCard({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10">
      <div><h2 className="font-heading text-2xl">{title}</h2>{note && <p className="text-sm text-muted-foreground">{note}</p>}</div>
      {children}
    </section>
  );
}

export function OwnerDashboard() {
  const [section, setSection] = useState<SectionId>("overview");
  const [days, setDays] = useState(30);
  const [demo, setDemo] = useState(false);
  const { data, error, isPending, refetch, isFetching } = useQuery({
    queryKey: ["owner", "overview", days, demo],
    queryFn: () => authedApi<Overview>(`/owner/overview?days=${days}&include_demo=${demo}`),
    refetchInterval: 60_000,
  });

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Date range" className="inline-flex rounded-full bg-muted p-1">
          {[7, 30, 90].map((d) => (
            <button key={d} type="button" aria-pressed={days === d} onClick={() => setDays(d)}
                    className={cn("rounded-full px-4 py-1.5 text-sm font-medium text-muted-foreground",
                                  days === d && "bg-background text-foreground shadow-sm")}>
              {d} days
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} className="size-4 accent-primary" />
          Include demonstration listings in auction figures
        </label>
      </div>

      <nav aria-label="Owner dashboard sections" className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
        {SECTIONS.map((s) => (
          <button key={s.id} type="button" aria-current={section === s.id ? "page" : undefined} onClick={() => setSection(s.id)}
                  className={cn("whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium text-muted-foreground ring-1 ring-foreground/10",
                                section === s.id && "bg-primary text-primary-foreground ring-primary")}>
            {s.label}
          </button>
        ))}
      </nav>

      {section === "users" ? <SectionCard title="Registered Users" note="Owner-only directory. Registration IP and approximate location are never visible to other roles."><AccountDirectory key="users" role="bidder" /></SectionCard>
      : section === "admins" ? <SectionCard title="Registered Admins" note="Every admin manages only their own auctions."><AccountDirectory key="admins" role="admin" /></SectionCard>
      : section === "admin-activity" ? <SectionCard title="Admin Activity" note="Auction counts per administrator (including the Owner's own listings)."><AdminActivity /></SectionCard>
      : section === "quotas" ? <SectionCard title="API Quota Monitoring" note="Percentages appear only when a real daily limit is known. Updates every minute."><QuotaMonitor /></SectionCard>
      : section === "suspensions" ? (
        <SectionCard title="Account Suspension Management" note="Suspended accounts are signed out, blocked from signing in and refused by every protected API. Find accounts to suspend under Registered Users / Registered Admins.">
          <h3 className="font-medium">Suspended users</h3><AccountDirectory key="suspended-users" role="bidder" onlySuspended />
          <h3 className="font-medium">Suspended admins</h3><AccountDirectory key="suspended-admins" role="admin" onlySuspended />
        </SectionCard>)
      : section === "audit" ? <SectionCard title="Platform Activity and Audit Logs" note="Read-only view of the tamper-evident audit chain."><AuditLog /></SectionCard>
      : isPending ? <Skeleton className="h-96 rounded-2xl" /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <>
          {section === "overview" && <>
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-busy={isFetching}>
            <Tile label="Unique visitors" value={n(data.traffic.visitors)} sub={`${n(data.traffic.views)} page views · ${days} days`} />
            <Tile label="Registered users" value={n(data.users.total)} sub={`${n(data.users.new_in_range)} new · ${days} days`} />
            <Tile label="Active users" value={n(data.users.active_30d)} sub={`${n(data.users.active_7d)} signed in this week`} />
            <Tile label="Live auctions" value={n(data.auctions.live)} sub={`${n(data.auctions.upcoming)} upcoming · ${n(data.auctions.completed)} completed`} />
          </dl>
          <RegistrationStats />
          </>}

          <div className="grid gap-6 lg:grid-cols-2">
            {section === "traffic" && <>
            <Card title="Traffic" note={`Daily page views (${data.timezone}). ${data.traffic.tracking}`}>
              <Columns data={data.traffic.daily.map((d) => ({ label: d.day, value: d.views, extra: `${d.visitors} unique` }))} unit="views" />
            </Card>
            <Card title="Peak activity hours"
                  note={data.traffic.peak_hour === null ? "No traffic recorded yet in this range." : `Busiest hour: ${hour(data.traffic.peak_hour)} ${data.timezone}`}>
              <Columns data={data.traffic.hourly.map((h) => ({ label: hour(h.hour), value: h.views, extra: `${h.bid_events} bid events` }))}
                       unit="views" highlight={data.traffic.peak_hour ?? undefined} dates={false} />
            </Card>
            </>}
            {section === "overview" && <>
            <Card title="Registrations" note="New accounts per day in the selected range.">
              <Columns data={data.users.daily.map((d) => ({ label: d.day, value: d.registrations }))} unit="registrations" />
              <details className="text-xs">
                <summary className="cursor-pointer text-muted-foreground">Monthly registrations (last 12 months)</summary>
                <table className="mt-2 w-full max-w-xs"><tbody>
                  {data.users.monthly.map((m) => <tr key={m.month}><td className="py-0.5">{m.month}</td><td className="py-0.5 text-right tabular-nums">{m.registrations}</td></tr>)}
                </tbody></table>
              </details>
            </Card>
            <Card title="Users" note={`${n(data.users.bidders_active)} bidders placed or revised a bid in the last ${days} days.`}>
              <Bars rows={[
                { label: "Bidders", value: data.users.bidders }, { label: "Admins", value: data.users.admins },
                { label: "Owners", value: data.users.owners },
              ]} />
            </Card>
            </>}
            {section === "auctions" && <>
            <Card title="Auctions" note={data.include_demo ? `Includes ${data.auctions.demo_listings} demonstration listings.` : "Real auctions only (demonstration listings excluded)."}>
              <Bars rows={[
                { label: "Live", value: data.auctions.live }, { label: "Upcoming", value: data.auctions.upcoming },
                { label: "Completed", value: data.auctions.completed }, { label: "Closing", value: data.auctions.closing },
                { label: "Cancelled", value: data.auctions.cancelled }, { label: "Draft", value: data.auctions.draft },
              ]} />
              <p className="text-xs text-muted-foreground">{n(data.auctions.total)} auctions in total · {n(data.auctions.created_in_range)} created in the last {days} days</p>
            </Card>
            <Card title="Outcomes and value" note="From verified results only; live bids are never valued.">
              <dl className="grid gap-3 sm:grid-cols-2">
                {data.auctions.results_by_currency.length === 0 ? (
                  <Tile label="Successful auctions" value="0" sub="No auction has closed with a winner yet" />
                ) : data.auctions.results_by_currency.map((r) => (
                  <Tile key={r.currency} label={`Winning bid value (${r.currency})`} value={formatMoney(r.winning_value, r.currency)}
                        sub={`${r.successful} successful of ${r.finalised} finalised`} />
                ))}
                <Tile label="Platform revenue" value="Unavailable" sub={data.revenue.reason} />
              </dl>
            </Card>
            </>}
            {section === "traffic" && <>
            <Card title="Top pages" note="Normalised routes; ids are never stored.">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground"><tr><th className="py-1 font-medium">Route</th><th className="py-1 text-right font-medium">Views</th><th className="py-1 text-right font-medium">Visitors</th></tr></thead>
                <tbody className="divide-y">
                  {data.traffic.top_routes.length === 0 && <tr><td colSpan={3} className="py-2 text-muted-foreground">No page views yet.</td></tr>}
                  {data.traffic.top_routes.map((r) => <tr key={r.route}><td className="py-1.5 font-mono text-xs">{r.route}</td><td className="py-1.5 text-right tabular-nums">{n(r.views)}</td><td className="py-1.5 text-right tabular-nums">{n(r.visitors)}</td></tr>)}
                </tbody>
              </table>
              {data.traffic.referrers.length > 0 && (
                <p className="text-xs text-muted-foreground">External referrers: {data.traffic.referrers.map((r) => `${r.referrer} (${r.views})`).join(", ")}</p>
              )}
            </Card>
            </>}
          </div>

          {section === "ai" && <AiSection ai={data.ai} days={days} />}
          <p className="text-xs text-muted-foreground">Updated {formatDateTime(data.generated_at)} · refreshes every minute.</p>
        </>
      )}
    </div>
  );
}

function AiSection({ ai, days }: { ai: Overview["ai"]; days: number }) {
  const cost = ai.usage.reduce((s, u) => s + (u.estimated_cost_usd ?? 0), 0);
  const unknown = ai.usage.some((u) => u.provider === "gemini" && u.estimated_cost_usd === null && u.total_tokens > 0);
  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10" aria-labelledby="ai-title">
      <h2 id="ai-title" className="flex items-center gap-2 font-heading text-xl"><Bot className="size-5 text-brass" aria-hidden /> AI providers and usage</h2>

      <QuotaMonitor />

      <div className="grid gap-3 md:grid-cols-2">
        {ai.providers.map((p) => (
          <div key={p.provider} className="grid content-start gap-2 rounded-xl bg-muted/40 p-4">
            <p className="flex items-center justify-between text-sm font-medium">
              <span className="capitalize">{p.provider} <span className="font-normal text-muted-foreground">({p.role})</span></span>
              <span className={p.configured ? "text-success" : "text-muted-foreground"}>{p.configured ? "Configured" : "Not configured"}</span>
            </p>
            {p.note && <p className="text-xs text-muted-foreground">{p.note}</p>}
            {p.models?.map((m) => (
              <p key={m.model} className="flex flex-wrap items-baseline justify-between gap-x-3 text-xs">
                <span><span className="text-muted-foreground">{m.position}.</span> <code>{m.model}</code></span>
                <span className={STATE[m.state]?.cls}>{STATE[m.state]?.label ?? m.state}</span>
                <span className="w-full text-muted-foreground">
                  {m.price ? `List price $${m.price.input_per_m} / $${m.price.output_per_m} per 1M input / output tokens` : "List price unavailable"}
                </span>
              </p>
            ))}
          </div>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
        <table className="w-full min-w-[720px] text-sm">
          <caption className="sr-only">AI usage per provider and model, last {days} days</caption>
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr>{["Provider / model", "Requests", "Errors", "Throttled", "Cache hits", "Input tokens", "Output tokens", "Thinking", "Avg latency", "List-price equiv."].map((h, i) =>
              <th key={h} scope="col" className={cn("px-3 py-2 font-medium", i > 0 && "text-right")}>{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y">
            {ai.usage.length === 0 && <tr><td colSpan={10} className="px-3 py-3 text-muted-foreground">No AI calls recorded in this range (usage is recorded from migration 015 onwards).</td></tr>}
            {ai.usage.map((u) => (
              <tr key={`${u.provider}-${u.model}`}>
                <td className="px-3 py-2"><span className="capitalize text-muted-foreground">{u.provider}</span> <code className="text-xs">{u.model}</code></td>
                <td className="px-3 py-2 text-right tabular-nums">{n(u.requests)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(u.errors)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(u.throttled)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(u.cache_hits)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{u.provider === "cache" ? "—" : n(u.input_tokens)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{u.provider === "cache" ? "—" : n(u.output_tokens)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{u.provider === "cache" ? "—" : n(u.thinking_tokens)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{u.avg_latency_ms === null ? "—" : `${n(u.avg_latency_ms)} ms`}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {u.provider === "cache" ? "$0" : u.estimated_cost_usd === null ? "Unavailable" : `$${u.estimated_cost_usd.toFixed(4)}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="grid gap-3 sm:grid-cols-3">
        <div className="grid gap-0.5 rounded-xl bg-muted/40 p-3">
          <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">List-price equivalent (estimate)</dt>
          <dd className="font-heading text-2xl tabular-nums">${cost.toFixed(4)} <span className="text-sm">USD</span></dd>
          <dd className="text-xs text-muted-foreground">Not a charge{unknown ? "; excludes models without a verified list price" : ""}</dd>
        </div>
        <div className="grid gap-0.5 rounded-xl bg-muted/40 p-3">
          <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">Actual billed amount</dt>
          <dd className="font-heading text-2xl">Billing data unavailable</dd>
          <dd className="text-xs text-muted-foreground">{ai.pricing.billed_note}</dd>
        </div>
        <div className="grid gap-0.5 rounded-xl bg-muted/40 p-3">
          <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">Free-quota usage and errors</dt>
          <dd className="font-heading text-2xl tabular-nums">{ai.usage.reduce((s, u) => s + u.requests, 0)} requests</dd>
          <dd className="text-xs text-muted-foreground">{ai.usage.reduce((s, u) => s + u.errors, 0)} provider/API errors · see API Quota Monitoring for limits</dd>
        </div>
      </dl>
      <p className="flex gap-2 text-xs text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        <span>
          {ai.pricing.basis}{" "}
          Token counts are exactly as reported by the provider. <a href={ai.pricing.source} target="_blank" rel="noreferrer" className="underline underline-offset-2">Pricing source<ExternalLink className="ml-0.5 inline size-3" aria-hidden /></a>, checked {ai.pricing.checked}.
        </span>
      </p>

      <div className="grid gap-3 md:grid-cols-2">
        <div className="grid content-start gap-1 rounded-xl bg-muted/40 p-4 text-sm">
          <p className="flex items-center gap-1.5 font-medium"><Clock className="size-4 text-brass" aria-hidden /> Rate limits and quota reset</p>
          <p>Next daily quota reset: <strong>{formatDateTime(ai.rate_limits.daily_reset_at)}</strong></p>
          <p className="text-xs text-muted-foreground">{ai.rate_limits.daily_reset_rule} {ai.rate_limits.limits_note}{" "}
            <a href={ai.rate_limits.source} target="_blank" rel="noreferrer" className="underline underline-offset-2">Source</a></p>
        </div>
        <div className="grid content-start gap-1 rounded-xl bg-muted/40 p-4 text-sm">
          <p className="font-medium">Recent throttling (429) from the provider</p>
          {ai.throttle_events.length === 0 ? <p className="text-xs text-muted-foreground">None recorded.</p> : (
            <ul className="grid gap-1 text-xs">
              {ai.throttle_events.map((e, i) => (
                <li key={i}>{formatDateTime(e.occurred_at)} · <code>{e.model}</code> · {e.status.replace("_", " ")}
                  {e.retry_after_s !== null && ` · retry after ${e.retry_after_s}s`}{e.quota_id && ` · ${e.quota_id}`}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

const hour = (h: number) => `${String(h).padStart(2, "0")}:00`;

function Tile({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="grid content-start gap-0.5 rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</dt>
      <dd className="font-heading text-3xl tabular-nums">{value}</dd>
      <dd className="text-xs text-muted-foreground">{sub}</dd>
    </div>
  );
}

function Card({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="grid content-start gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10">
      <div><h2 className="font-heading text-xl">{title}</h2>{note && <p className="text-xs text-muted-foreground">{note}</p>}</div>
      {children}
    </section>
  );
}

/** Single-series horizontal bars with direct value labels. */
function Bars({ rows }: { rows: { label: string; value: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid gap-2.5">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[90px_minmax(0,1fr)_48px] items-center gap-3 text-sm" title={`${r.label}: ${r.value}`}>
          <span className="truncate text-muted-foreground">{r.label}</span>
          <span className="h-3 rounded-r bg-muted/60" aria-hidden>
            <span className="block h-full rounded-r bg-primary" style={{ width: `${(r.value / max) * 100}%`, minWidth: r.value ? 4 : 0 }} />
          </span>
          <span className="text-right tabular-nums">{n(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Single-series column chart: hover value, first/last labels, optional highlighted column and a data table. */
function Columns({ data, unit, highlight, dates = true }: {
  data: { label: string; value: number; extra?: string }[]; unit: string; highlight?: number; dates?: boolean;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const total = data.reduce((s, d) => s + d.value, 0);
  const fmt = (l: string) => (dates ? new Date(`${l}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : l);
  return (
    <div className="grid gap-2">
      <div className="flex h-36 items-end gap-[2px] border-b border-border" role="img" aria-label={`${total} ${unit}`}>
        {data.map((d, i) => (
          <div key={d.label} className="group relative flex h-full flex-1 items-end" title={`${fmt(d.label)}: ${d.value} ${unit}${d.extra ? ` · ${d.extra}` : ""}`}>
            <div className={cn("w-full rounded-t-sm", i === highlight ? "bg-brass" : "bg-primary", d.value === 0 && "bg-transparent")}
                 style={{ height: `${(d.value / max) * 100}%`, minHeight: d.value ? 3 : 0 }} />
            <span className="pointer-events-none absolute -top-6 left-1/2 z-10 hidden -translate-x-1/2 whitespace-nowrap rounded bg-foreground px-1.5 py-0.5 text-[11px] text-background group-hover:block">
              {d.value}
            </span>
          </div>
        ))}
      </div>
      <div className="flex justify-between text-xs text-muted-foreground">
        <span>{fmt(data[0]?.label ?? "")}</span><span>{n(total)} {unit}</span><span>{fmt(data.at(-1)?.label ?? "")}</span>
      </div>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted-foreground">Show data</summary>
        <table className="mt-2 w-full max-w-sm"><tbody>
          {data.map((d) => <tr key={d.label}><td className="py-0.5">{fmt(d.label)}</td><td className="py-0.5 text-right tabular-nums">{d.value}</td><td className="py-0.5 pl-3 text-muted-foreground">{d.extra}</td></tr>)}
        </tbody></table>
      </details>
    </div>
  );
}
