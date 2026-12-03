"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { PeriodFilter, type Period } from "./accounts";

const n = (v: number | null | undefined) => (v ?? 0).toLocaleString("en-IN");

/* ------------------------------------------------------------ registrations */
interface Reg {
  users_total: number; admins_total: number; users_7d: number; users_30d: number; users_90d: number;
  admins_7d: number; admins_30d: number; admins_90d: number; suspended: number;
  daily: { day: string; users: number; admins: number }[];
}

export function RegistrationStats() {
  const [period, setPeriod] = useState<Period>("30");
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["owner", "registrations", period], queryFn: () => authedApi<Reg>(`/owner/registrations?period=${period}`),
  });
  if (isPending) return <Skeleton className="h-64 rounded-2xl" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  const max = Math.max(1, ...data.daily.map((d) => d.users + d.admins));
  const totalUsers = data.daily.reduce((s, d) => s + d.users, 0);
  const totalAdmins = data.daily.reduce((s, d) => s + d.admins, 0);
  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-heading text-xl">Registrations</h2>
        <PeriodFilter value={period} onChange={setPeriod} />
      </div>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[["Registered users", data.users_total, `${data.users_7d} · ${data.users_30d} · ${data.users_90d} new (7 / 30 / 90 days)`],
          ["Registered admins", data.admins_total, `${data.admins_7d} · ${data.admins_30d} · ${data.admins_90d} new (7 / 30 / 90 days)`],
          ["In selected period", totalUsers + totalAdmins, `${totalUsers} users · ${totalAdmins} admins`],
          ["Suspended accounts", data.suspended, "users and admins"]].map(([label, value, sub]) => (
          <div key={String(label)} className="grid gap-0.5 rounded-xl bg-muted/40 p-3">
            <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</dt>
            <dd className="font-heading text-2xl tabular-nums">{n(Number(value))}</dd>
            <dd className="text-xs text-muted-foreground">{sub}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-2">
        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-primary" aria-hidden /> Users</span>
          <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-brass" aria-hidden /> Admins</span>
          <span className="ml-auto">Daily registrations (IST)</span>
        </div>
        <div className="flex h-32 items-end gap-[2px] border-b border-border" role="img" aria-label={`${totalUsers} users and ${totalAdmins} admins registered`}>
          {data.daily.map((d) => (
            <div key={d.day} className="flex h-full flex-1 flex-col justify-end gap-[2px]" title={`${d.day}: ${d.users} users, ${d.admins} admins`}>
              {d.admins > 0 && <div className="w-full rounded-t-sm bg-brass" style={{ height: `${(d.admins / max) * 100}%` }} />}
              {d.users > 0 && <div className={cn("w-full bg-primary", d.admins === 0 && "rounded-t-sm")} style={{ height: `${(d.users / max) * 100}%` }} />}
            </div>
          ))}
        </div>
        <div className="flex justify-between text-xs text-muted-foreground"><span>{data.daily[0]?.day}</span><span>{data.daily.at(-1)?.day}</span></div>
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">Show data</summary>
          <table className="mt-2 w-full max-w-sm"><thead><tr className="text-muted-foreground"><th className="text-left font-normal">Day</th><th className="text-right font-normal">Users</th><th className="text-right font-normal">Admins</th></tr></thead><tbody>
            {data.daily.filter((d) => d.users || d.admins).map((d) => <tr key={d.day}><td>{d.day}</td><td className="text-right tabular-nums">{d.users}</td><td className="text-right tabular-nums">{d.admins}</td></tr>)}
          </tbody></table>
        </details>
      </div>
    </section>
  );
}

/* ----------------------------------------------------------- admin activity */
interface AdminRow {
  id: string; full_name: string; email: string; role: string; is_suspended: boolean; created: number; drafts: number;
  active: number; completed: number; cancelled: number; successful: number; last_activity: string | null;
}

export function AdminActivity() {
  const { data, error, isPending, refetch } = useQuery({ queryKey: ["owner", "admin-activity"], queryFn: () => authedApi<AdminRow[]>("/owner/admin-activity") });
  if (isPending) return <Skeleton className="h-48 rounded-2xl" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  return (
    <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
      <table className="w-full min-w-[760px] text-sm">
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>{["Admin", "Created", "Drafts", "Active", "Completed", "Successful", "Cancelled", "Last activity", "Status"].map((h, i) =>
            <th key={h} scope="col" className={cn("px-3 py-2 font-medium", i > 0 && i < 7 && "text-right")}>{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y">
          {data.map((a) => (
            <tr key={a.id}>
              <td className="px-3 py-2"><span className="font-medium">{a.full_name || a.email}</span>{a.role === "owner" && <span className="ml-1.5 text-xs text-brass">Owner</span>}<span className="block text-xs text-muted-foreground">{a.email}</span></td>
              {[a.created, a.drafts, a.active, a.completed, a.successful, a.cancelled].map((v, i) => <td key={i} className="px-3 py-2 text-right tabular-nums">{n(v)}</td>)}
              <td className="whitespace-nowrap px-3 py-2">{a.last_activity ? formatDateTime(a.last_activity) : "—"}</td>
              <td className="px-3 py-2">{a.is_suspended ? <span className="text-destructive">Suspended</span> : "Active"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ------------------------------------------------------------ quota monitor */
interface ProviderQuota {
  provider: "gemini" | "groq"; label: string; role: string; configured: boolean; window: string;
  requests_used: number; app_requests_in_window: number; daily_request_limit: number | null; limit_source: string | null; remaining: number | null;
  percent: number | null; level: string; next_reset: string | null; provider_reset_timer: string | null;
  provider_reported: { requests_per_day: number; remaining_requests: number; tokens_per_minute: number; remaining_tokens: number; observed_at: string } | null;
  owner_setting: { daily_request_limit: number | null; note: string | null } | null;
  month_requests: number; input_tokens_window: number; output_tokens_window: number; total_tokens_month: number;
  throttled_window: number; errors_window: number; blocked_window: number;
  recent_errors: { occurred_at: string; model: string; status: string; retry_after_s: number | null }[];
}
interface Quotas { providers: ProviderQuota[]; policy: string }

const SOURCE: Record<string, string> = {
  provider_reported: "reported by GroqCloud in its x-ratelimit response headers (requests per day)",
  owner_configured: "an application-configured daily usage ceiling set by the Owner — not the provider's official quota",
  env_configured: "an application-configured daily usage ceiling from the server environment — not the provider's official quota",
};
const BAR: Record<string, string> = { ok: "bg-success", warning: "bg-brass", high: "bg-orange-500", critical: "bg-destructive", exhausted: "bg-destructive" };
const LEVEL: Record<string, string> = { ok: "Within limit", warning: "70% used", high: "85% used", critical: "95% used", exhausted: "Limit reached: AI uses fallbacks", unknown: "" };

export function QuotaMonitor() {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["owner", "ai-quotas"], queryFn: () => authedApi<Quotas>("/owner/ai-quotas"), refetchInterval: 60_000,
  });
  if (isPending) return <Skeleton className="h-64 rounded-2xl" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 lg:grid-cols-2">{data.providers.map((p) => <QuotaCard key={p.provider} p={p} />)}</div>
      <p className="flex gap-2 text-xs text-muted-foreground"><AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />{data.policy}</p>
    </div>
  );
}

function QuotaCard({ p }: { p: ProviderQuota }) {
  const qc = useQueryClient();
  const [limit, setLimit] = useState(p.owner_setting?.daily_request_limit?.toString() ?? "");
  const save = useMutation({
    mutationFn: () => authedApi(`/owner/ai-quotas/${p.provider}`, {
      method: "PUT", body: JSON.stringify({ daily_request_limit: limit.trim() ? Number(limit) : null }),
    }),
    onSuccess: () => { toast.success("Limit saved"); void qc.invalidateQueries({ queryKey: ["owner", "ai-quotas"] }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  const pct = p.percent;
  return (
    <section className="grid content-start gap-3 rounded-2xl bg-card p-5 ring-1 ring-foreground/10" aria-label={`${p.label} quota`}>
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-heading text-lg">{p.label} <span className="text-sm font-normal capitalize text-muted-foreground">– {p.role}</span></h3>
        <span className={cn("text-xs font-medium", p.configured ? "text-success" : "text-muted-foreground")}>{p.configured ? "Configured" : "Not configured"}</span>
      </div>
      {pct === null ? (
        <div className="grid gap-1.5 rounded-xl bg-brass/10 p-3 ring-1 ring-brass/30" role="status">
          <p className="flex items-center gap-1.5 text-sm font-medium"><AlertTriangle className="size-4 text-brass" aria-hidden /> Quota unavailable: no daily limit is known</p>
          <p className="text-sm"><strong>{n(p.requests_used)}</strong> requests used in this window. No percentage is shown, because none can be calculated honestly.</p>
          <p className="text-xs text-muted-foreground">
            {p.provider === "gemini"
              ? "Google does not expose this project's daily quota through the API. Set an application-configured daily usage ceiling below to enable the progress bar (the app stops calling Gemini when it is reached)."
              : "GroqCloud has not reported its rate-limit headers yet (they arrive with the first request)."}
          </p>
        </div>
      ) : (
        <div className="grid gap-1">
          <div className="h-3 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100}
               aria-valuenow={Math.min(pct, 100)} aria-label={`${p.label} daily requests used`}>
            <div className={cn("h-full rounded-full transition-[width]", BAR[p.level])} style={{ width: `${Math.min(pct, 100)}%` }} />
          </div>
          <p className="text-sm"><strong>{n(p.requests_used)} / {n(p.daily_request_limit)}</strong> requests used ({pct}%) · {n(p.remaining)} remaining
            {LEVEL[p.level] && <span className={cn("ml-2 text-xs font-medium", p.level === "ok" ? "text-success" : "text-destructive")}>{LEVEL[p.level]}</span>}</p>
          <p className="text-xs text-muted-foreground">
            Usage % = requests used ÷ limit × 100. The limit is {SOURCE[p.limit_source ?? ""] ?? "unknown"}.
            {p.limit_source === "provider_reported" && p.provider_reported && ` Reading from ${formatDateTime(p.provider_reported.observed_at)}; this app sent ${n(p.app_requests_in_window)} of these in the last 24 hours.`}
          </p>
        </div>
      )}
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        <dt className="text-muted-foreground">Window</dt><dd>{p.window}</dd>
        <dt className="text-muted-foreground">Next reset</dt>
        <dd>{p.next_reset ? formatDateTime(p.next_reset) : p.provider_reset_timer ? `Provider timer: ${p.provider_reset_timer}` : "Unavailable"}</dd>
        {p.provider_reported && <>
          <dt className="text-muted-foreground">Provider-reported limits</dt>
          <dd>{n(p.provider_reported.requests_per_day)} requests/day · {n(p.provider_reported.tokens_per_minute)} tokens/min
            <span className="block text-muted-foreground">as of {formatDateTime(p.provider_reported.observed_at)}</span></dd>
        </>}
        <dt className="text-muted-foreground">Tokens in window</dt><dd>{n(p.input_tokens_window)} in · {n(p.output_tokens_window)} out</dd>
        <dt className="text-muted-foreground">This month</dt><dd>{n(p.month_requests)} requests · {n(p.total_tokens_month)} tokens</dd>
        <dt className="text-muted-foreground">Errors / throttled / blocked</dt><dd>{p.errors_window} / {p.throttled_window} / {p.blocked_window}</dd>
      </dl>
      {p.recent_errors.length > 0 && (
        <ul className="grid gap-0.5 text-xs text-muted-foreground">
          {p.recent_errors.map((e, i) => <li key={i}>{formatDateTime(e.occurred_at)} · <code>{e.model}</code> · {e.status.replace(/_/g, " ")}{e.retry_after_s !== null && ` · retry after ${e.retry_after_s}s`}</li>)}
        </ul>
      )}
      <form className="flex flex-wrap items-end gap-2 border-t pt-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="grid gap-1 text-xs">
          <span className="text-muted-foreground">
            {p.provider === "gemini" ? "Application-configured daily usage ceiling (requests/day; not Google's official quota)" : "Optional lower daily ceiling for this app (requests/day)"}
          </span>
          <Input type="number" min={1} value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="e.g. 1000" className="h-8 w-40" />
        </label>
        <Button type="submit" size="sm" variant="outline" disabled={save.isPending}>Save limit</Button>
      </form>
    </section>
  );
}

/* ------------------------------------------------------------------ audit */
interface Audit { total: number; items: { chain_seq: number; created_at: string; action: string; entity_type: string; entity_id: string | null; actor_name: string; actor_role: string | null; metadata: Record<string, unknown> }[] }

export function AuditLog() {
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["owner", "audit", filter, page],
    queryFn: () => authedApi<Audit>(`/owner/audit?limit=50&offset=${page * 50}${filter ? `&action=${filter}` : ""}`),
  });
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-2">
        {["", "account.", "auction.", "bid.", "ai.", "profile."].map((f) => (
          <Button key={f || "all"} size="sm" variant={filter === f ? "default" : "outline"} className="h-7" onClick={() => { setFilter(f); setPage(0); }}>
            {f ? f.replace(".", "") : "All events"}
          </Button>
        ))}
        {data && <span className="ml-auto text-xs text-muted-foreground">{n(data.total)} events · hash-chained, append-only</span>}
      </div>
      {isPending ? <Skeleton className="h-48 rounded-2xl" /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground"><tr>{["#", "When", "Event", "Actor", "Subject", "Details"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y">
              {data.items.map((r) => (
                <tr key={r.chain_seq}>
                  <td className="px-3 py-1.5 tabular-nums text-muted-foreground">{r.chain_seq}</td>
                  <td className="whitespace-nowrap px-3 py-1.5">{formatDateTime(r.created_at)}</td>
                  <td className="px-3 py-1.5"><code className="text-xs">{r.action}</code></td>
                  <td className="px-3 py-1.5">{r.actor_name || (r.actor_role ? r.actor_role : "System")}</td>
                  <td className="px-3 py-1.5 text-xs text-muted-foreground">{r.entity_type}{r.entity_id ? ` ${r.entity_id.slice(0, 8)}…` : ""}</td>
                  <td className="max-w-[280px] truncate px-3 py-1.5 text-xs text-muted-foreground" title={JSON.stringify(r.metadata)}>{JSON.stringify(r.metadata)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > 50 && (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Newer</Button>
          <Button size="sm" variant="outline" disabled={(page + 1) * 50 >= data.total} onClick={() => setPage((p) => p + 1)}>Older</Button>
        </div>
      )}
    </div>
  );
}
