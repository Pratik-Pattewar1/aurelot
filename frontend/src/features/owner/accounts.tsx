"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Eye, RotateCcw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/query-state";
import { Input } from "@/components/ui/input";
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Period = "7" | "30" | "90" | "all";
const PAGE = 25;
export const PERIODS: { value: Period; label: string }[] = [
  { value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 90 days" }, { value: "all", label: "All time" },
];

export interface Account {
  id: string; full_name: string; email: string; role: "bidder" | "admin"; created_at: string; is_suspended: boolean;
  suspended_at: string | null; suspension_reason: string | null; last_sign_in_at: string | null; auth_method: string;
  ip_address: string | null; city: string | null; region: string | null; country: string | null; geo_status: string | null;
  auctions_created: number; auctions_published: number; auctions_completed: number; auctions_bid_on: number;
}
interface Directory { total: number; window: string; items: Account[] }
interface Detail extends Account { status_history: { action: string; reason: string | null; created_at: string; actor_name: string }[] }

export const NOT_RECORDED = "Not recorded at registration";

/** Approximate IP-based location. Distinguishes "never recorded" from a failed lookup. */
export function location(a: Pick<Account, "city" | "region" | "country" | "geo_status">): string {
  const parts = [a.city, a.region, a.country].filter(Boolean);
  if (parts.length) return parts.join(", ");
  switch (a.geo_status) {
    case null: case undefined: case "not_captured": return NOT_RECORDED;
    case "private_ip": return "Local/private network (not geolocatable)";
    case "disabled": return "Unavailable (lookup disabled)";
    default: return "Unavailable (lookup failed)";
  }
}

/** Registration IP as observed by the backend; never invented. */
export function ipText(a: Pick<Account, "ip_address" | "geo_status">): string {
  if (!a.ip_address) return NOT_RECORDED;
  return a.geo_status === "private_ip" ? `${a.ip_address} (local/private network)` : a.ip_address;
}

export function PeriodFilter({ value, onChange }: { value: Period; onChange: (p: Period) => void }) {
  return (
    <div role="group" aria-label="Registration period" className="flex flex-wrap gap-2">
      {PERIODS.map((p) => (
        <button key={p.value} type="button" aria-pressed={value === p.value} onClick={() => onChange(p.value)}
                className={cn("h-10 border px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-oxblood",
                              value === p.value ? "border-oxblood bg-oxblood text-white" : "border-plinth text-oxblood hover:bg-stone")}>
          {p.label}
        </button>
      ))}
    </div>
  );
}

function StatusPill({ suspended }: { suspended: boolean }) {
  return (
    <span className={cn("rounded-sm px-2 py-0.5 text-xs font-medium",
                        suspended ? "bg-oxblood/10 text-oxblood" : "bg-[#dce7df] text-[#1f4a36]")}>
      {suspended ? "Suspended" : "Active"}
    </span>
  );
}

/** Registered Users / Registered Admins directory with period filter and account actions (Owner only). */
export function AccountDirectory({ role, onlySuspended = false }: { role: "bidder" | "admin"; onlySuspended?: boolean }) {
  const [period, setPeriod] = useState<Period>(onlySuspended ? "all" : "30");
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<string | null>(null);
  const [action, setAction] = useState<{ kind: "suspend" | "activate"; account: Account } | null>(null);
  const size = onlySuspended ? 200 : PAGE;
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["owner", "accounts", role, period, term, page],
    queryFn: () => authedApi<Directory>(`/owner/accounts?role=${role}&period=${period}&limit=${size}&offset=${(page - 1) * size}${term ? `&q=${encodeURIComponent(term)}` : ""}`),
    placeholderData: keepPreviousData,
  });
  const items = (data?.items ?? []).filter((a) => !onlySuspended || a.is_suspended);
  const admins = role === "admin";
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / size));

  return (
    <div className="grid gap-4">
      {!onlySuspended && (
        <div className="grid gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <PeriodFilter value={period} onChange={(p) => { setPeriod(p); setPage(1); }} />
            <form role="search" className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(search.trim()); setPage(1); }}>
              <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name or email" maxLength={100}
                     aria-label={`Search ${admins ? "admins" : "users"} by name or email`} className="h-9 w-56" />
              <Button type="submit" size="sm" variant="outline" className="h-9">Search</Button>
              {term && <Button type="button" size="sm" variant="ghost" className="h-9" onClick={() => { setSearch(""); setTerm(""); setPage(1); }}>Clear</Button>}
            </form>
          </div>
          {data && (
            <p className="text-sm text-muted-foreground" aria-live="polite">
              <strong className="text-foreground">{data.total}</strong> registered {admins ? "admin" : "user"}{data.total === 1 ? "" : "s"}
              {term && <> matching “{term}”</>} · {data.window}
            </p>
          )}
        </div>
      )}
      {isPending ? <Skeleton className="h-48 rounded-sm" /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> :
        items.length === 0 ? <EmptyState title={onlySuspended ? "No suspended accounts" : "No registrations in this period"} description="" /> : (
          <div className="overflow-x-auto rounded-sm border border-plinth">
            <table className="w-full min-w-[900px] text-sm">
              <thead className="bg-stone text-left text-xs text-muted-foreground">
                <tr>
                  {["Name", "Email", "Registration date", "Time", "Location (approx.)", admins ? "Registration IP · auctions (created / published / completed)" : "Registration IP",
                    "Last sign-in", "Method", "Status", "Actions"].map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium">{h}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y">
                {items.map((a) => (
                  <tr key={a.id}>
                    <td className="px-3 py-2 font-medium">{a.full_name || "—"}</td>
                    <td className="px-3 py-2">{a.email}</td>
                    <td className="whitespace-nowrap px-3 py-2">{new Date(a.created_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}</td>
                    <td className="whitespace-nowrap px-3 py-2">{new Date(a.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</td>
                    <td className="px-3 py-2">{location(a)}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {ipText(a)}
                      {admins && <span className="block text-xs text-muted-foreground">Auctions {a.auctions_created} / {a.auctions_published} / {a.auctions_completed}</span>}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">{a.last_sign_in_at ? formatDateTime(a.last_sign_in_at) : "Never"}</td>
                    <td className="px-3 py-2 capitalize">{a.auth_method}</td>
                    <td className="px-3 py-2"><StatusPill suspended={a.is_suspended} /></td>
                    <td className="px-3 py-2">
                      <div className="flex gap-1">
                        <Button size="icon-sm" variant="ghost" aria-label={`View ${a.email}`} onClick={() => setDetail(a.id)}><Eye aria-hidden /></Button>
                        {a.is_suspended ? (
                          <Button size="sm" variant="outline" className="h-7" onClick={() => setAction({ kind: "activate", account: a })}>
                            <RotateCcw aria-hidden /> Activate
                          </Button>
                        ) : (
                          <Button size="sm" variant="outline" className="h-7 text-destructive" onClick={() => setAction({ kind: "suspend", account: a })}>
                            <Ban aria-hidden /> Suspend
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      {!onlySuspended && <Pagination page={Math.min(page, pages)} pages={pages} onChange={setPage}
                                     label={`${admins ? "Admin" : "User"} directory pages`} />}
      {detail && <AccountDetail id={detail} onClose={() => setDetail(null)} />}
      {action && <StatusDialog action={action} onClose={() => setAction(null)} />}
    </div>
  );
}

function StatusDialog({ action, onClose }: { action: { kind: "suspend" | "activate"; account: Account }; onClose: () => void }) {
  const qc = useQueryClient();
  const [reason, setReason] = useState("");
  const { kind, account } = action;
  const run = useMutation({
    mutationFn: () => authedApi(`/owner/accounts/${account.id}/${kind}`, {
      method: "POST", ...(kind === "suspend" ? { body: JSON.stringify({ reason: reason.trim() }) } : {}),
    }),
    onSuccess: () => {
      toast.success(kind === "suspend" ? `${account.email} suspended` : `${account.email} reactivated`);
      void qc.invalidateQueries({ queryKey: ["owner"] });
      onClose();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Something went wrong"),
  });
  const kindLabel = account.role === "admin" ? "admin" : "user";
  return (
    <AlertDialog open onOpenChange={(o) => !o && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{kind === "suspend" ? `Suspend this ${kindLabel}?` : `Reactivate this ${kindLabel}?`}</AlertDialogTitle>
          <AlertDialogDescription>
            {kind === "suspend"
              ? `${account.email} will be signed out everywhere and blocked from signing in, ${account.role === "admin" ? "creating or managing auctions" : "bidding"} and every protected action. Existing auctions and bids are kept unchanged.`
              : `${account.email} can sign in again with exactly the same ${kindLabel} permissions as before. The role is not changed.`}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {kind === "suspend" && (
          <div className="grid gap-2">
            <Label htmlFor="suspend-reason">Reason (recorded in the audit log)</Label>
            <Textarea id="suspend-reason" rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)}
                      placeholder="e.g. Repeated listing policy violations" />
          </div>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={run.isPending}>Cancel</AlertDialogCancel>
          <Button variant={kind === "suspend" ? "destructive" : "default"}
                  disabled={run.isPending || (kind === "suspend" && reason.trim().length < 5)} onClick={() => run.mutate()}>
            {run.isPending ? "Working…" : kind === "suspend" ? "Suspend account" : "Activate account"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function AccountDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, isPending } = useQuery({ queryKey: ["owner", "account", id], queryFn: () => authedApi<Detail>(`/owner/accounts/${id}`) });
  return (
    <AlertDialog open onOpenChange={(o) => !o && onClose()}>
      <AlertDialogContent className="max-w-lg">
        <AlertDialogHeader>
          <AlertDialogTitle>Account details</AlertDialogTitle>
          <AlertDialogDescription>Owner-only. IP address and location are approximate and never shown to other roles.</AlertDialogDescription>
        </AlertDialogHeader>
        {isPending || !data ? <Skeleton className="h-40" /> : (
          <div className="grid gap-3 text-sm">
            <dl className="grid grid-cols-[150px_1fr] gap-x-3 gap-y-1.5">
              <dt className="text-muted-foreground">Name</dt><dd>{data.full_name || "—"}</dd>
              <dt className="text-muted-foreground">Email</dt><dd className="break-all">{data.email}</dd>
              <dt className="text-muted-foreground">Account type</dt><dd>{data.role === "admin" ? "Admin" : "User"}</dd>
              <dt className="text-muted-foreground">Registered</dt><dd>{formatDateTime(data.created_at)}</dd>
              <dt className="text-muted-foreground">Last sign-in</dt><dd>{data.last_sign_in_at ? formatDateTime(data.last_sign_in_at) : "Never"}</dd>
              <dt className="text-muted-foreground">Sign-in method</dt><dd className="capitalize">{data.auth_method}</dd>
              <dt className="text-muted-foreground">Registration IP</dt><dd>{ipText(data)}</dd>
              <dt className="text-muted-foreground">Location (approx.)</dt><dd>{location(data)}</dd>
              <dt className="text-muted-foreground">Status</dt><dd><StatusPill suspended={data.is_suspended} />{data.suspension_reason && <span className="ml-2 text-muted-foreground">{data.suspension_reason}</span>}</dd>
              {data.role === "admin"
                ? <><dt className="text-muted-foreground">Auctions</dt><dd>{data.auctions_created} created · {data.auctions_published} published · {data.auctions_completed} completed</dd></>
                : <><dt className="text-muted-foreground">Auctions bid on</dt><dd>{data.auctions_bid_on}</dd></>}
            </dl>
            <div>
              <p className="mb-1 font-medium">Suspension / activation history</p>
              {data.status_history.length === 0 ? <p className="text-muted-foreground">No changes.</p> : (
                <ul className="grid gap-1">
                  {data.status_history.map((h, i) => (
                    <li key={i} className="text-xs"><span className="font-medium capitalize">{h.action}</span> · {formatDateTime(h.created_at)}
                      {h.actor_name && ` · by ${h.actor_name}`}{h.reason && ` · ${h.reason}`}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
        <AlertDialogFooter><AlertDialogCancel>Close</AlertDialogCancel></AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
