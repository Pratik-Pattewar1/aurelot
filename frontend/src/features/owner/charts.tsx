"use client";

import { cn } from "@/lib/utils";

/*
 * Figma 08 "Reusable reports, charts and tables": grouped columns (Users = Oxblood, Admins = Carbon)
 * on one shared axis, a legend, hover values and an accessible data table. Colour is never the only
 * signal: series order is fixed (Users left, Admins right) and every value is in the table.
 */
export const SERIES = [
  { key: "users", label: "Users", color: "bg-oxblood" },
  { key: "admins", label: "Admins", color: "bg-carbon" },
] as const;

type Row = { label: string; users: number; admins: number };

const n = (v: number) => v.toLocaleString("en-IN");

/** 0 and 3–5 "nice" ticks (1, 2, 5 × 10^k) covering the maximum. */
export function ticks(max: number): number[] {
  const raw = Math.max(1, max) / 4;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * pow).find((c) => c >= raw) ?? 10 * pow);
  const top = Math.ceil(Math.max(1, max) / step) * step;
  return Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
}

export function Legend({ totals }: { totals?: { users: number; admins: number } }) {
  return (
    <ul className="flex flex-wrap items-center gap-5 text-sm" aria-label="Legend">
      {SERIES.map((s) => (
        <li key={s.key} className="flex items-center gap-2">
          <span className={cn("size-3", s.color)} aria-hidden />
          {s.label}
          {totals && <span className="font-mono text-oxblood">{n(totals[s.key])}</span>}
        </li>
      ))}
    </ul>
  );
}

export function GroupedColumns({ rows, caption, labelEvery = 1, height = "h-44" }: {
  rows: Row[]; caption: string; labelEvery?: number; height?: string;
}) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.users, r.admins]));
  const axis = ticks(max);
  const top = axis.at(-1) ?? 1;
  return (
    <figure className="grid gap-3">
      <div className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-2">
        <div className={cn("relative font-mono text-[11px] text-muted-foreground", height)} aria-hidden>
          {axis.map((t) => (
            <span key={t} className="absolute right-0" style={{ bottom: `${(t / top) * 100}%`, transform: "translateY(50%)" }}>{t}</span>
          ))}
        </div>
        <div className={cn("relative", height)}>
          {axis.map((t) => (
            <span key={t} className={cn("absolute inset-x-0 border-t", t === 0 ? "border-carbon/40" : "border-plinth")} style={{ bottom: `${(t / top) * 100}%` }} aria-hidden />
          ))}
          <div className="relative flex h-full items-end gap-1 sm:gap-2" role="img" aria-label={caption}>
            {rows.map((r) => (
              <div key={r.label} className="group relative flex h-full min-w-0 flex-1 items-end justify-center gap-[2px]"
                   title={`${r.label}: ${r.users} users, ${r.admins} admins`}>
                {SERIES.map((s) => (
                  <span key={s.key} className={cn("w-full max-w-6 rounded-t-[3px]", s.color, r[s.key] === 0 && "opacity-0")}
                        style={{ height: `${(r[s.key] / top) * 100}%`, minHeight: r[s.key] ? 3 : 0 }} />
                ))}
                <span className="pointer-events-none absolute -top-7 left-1/2 z-10 hidden -translate-x-1/2 whitespace-nowrap bg-carbon px-1.5 py-0.5 text-[11px] text-white group-hover:block">
                  {r.users} + {r.admins}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-2" aria-hidden>
        <span />
        <div className="flex gap-1 sm:gap-2">
          {rows.map((r, i) => {
            // Labels are centred over their column and may be wider than it; every other one is
            // hidden on small screens so neighbouring labels never collide.
            const shown = i % labelEvery === 0;
            const mobileHidden = (i / labelEvery) % 2 === 1;
            return (
              <span key={r.label} className="relative h-4 min-w-0 flex-1">
                {shown && (
                  <span className={cn("absolute left-1/2 -translate-x-1/2 whitespace-nowrap font-mono text-[11px] text-muted-foreground",
                    mobileHidden && "hidden sm:inline")}>
                    {r.label}
                  </span>
                )}
              </span>
            );
          })}
        </div>
      </div>
      <details className="text-sm">
        <summary className="w-fit cursor-pointer border border-plinth px-3 py-1.5 text-oxblood">Show data</summary>
        <table className="mt-2 w-full max-w-sm text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead><tr className="text-muted-foreground"><th className="text-left font-normal">Period</th><th className="text-right font-normal">Users</th><th className="text-right font-normal">Admins</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.label}><td className="py-0.5">{r.label}</td><td className="text-right tabular-nums">{r.users}</td><td className="text-right tabular-nums">{r.admins}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}

/** Figma "User distribution": one segmented bar, then a labelled list with counts and shares. */
export function Distribution({ total, parts }: { total: number; parts: { label: string; value: number; color: string }[] }) {
  const sum = Math.max(1, parts.reduce((s, p) => s + p.value, 0));
  return (
    <div className="grid gap-5">
      <p className="flex items-end gap-4"><span className="font-heading text-6xl leading-none tabular-nums">{n(total)}</span><span className="pb-1 font-medium">Registered accounts</span></p>
      <div className="flex h-3 w-full gap-[2px]" aria-hidden>
        {parts.filter((p) => p.value > 0).map((p) => <span key={p.label} className={p.color} style={{ width: `${(p.value / sum) * 100}%`, minWidth: 4 }} />)}
      </div>
      <ul className="grid gap-3">
        {parts.map((p) => (
          <li key={p.label} className="flex items-center gap-3 text-sm">
            <span className={cn("size-2.5", p.color)} aria-hidden />
            <span className="flex-1">{p.label}</span>
            <span className="tabular-nums">{n(p.value)}</span>
            <span className="w-14 text-right font-mono text-muted-foreground">{((p.value / sum) * 100).toFixed(1)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Single-series horizontal bars with direct value labels (Figma "Auctions by status" / "by outcome"). */
export function Bars({ rows, color = "bg-oxblood" }: { rows: { label: string; value: number; color?: string }[]; color?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid gap-3">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[minmax(6rem,9rem)_minmax(0,1fr)_3rem] items-center gap-3 text-sm" title={`${r.label}: ${r.value}`}>
          <span className="truncate">{r.label}</span>
          <span className="h-2 bg-stone" aria-hidden>
            <span className={cn("block h-full", r.color ?? color)} style={{ width: `${(r.value / max) * 100}%`, minWidth: r.value ? 4 : 0 }} />
          </span>
          <span className="text-right font-mono tabular-nums">{n(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}
