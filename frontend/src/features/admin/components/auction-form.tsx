"use client";

import { Lock } from "lucide-react";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api/client";
import type { AuctionAdminDetail, AuctionInput, AuctionStatus } from "@/lib/api/types";
import {
  isoToLocalInput,
  localInputToIso,
  localTimezoneLabel,
  paiseToRupeesInput,
  rupeesToPaise,
} from "@/lib/format";
import { cn } from "@/lib/utils";
import { CATEGORIES } from "@/lib/categories";

type Field = keyof AuctionInput;
const ALL_FIELDS: Field[] = [
  "title", "description", "category", "item_condition", "starting_price",
  "reserve_price", "start_time", "end_time", "show_bid_count",
];
/** Mirrors backend/app/domain/auction_rules.py EDITABLE_BY_STATUS. */
export function editableFields(status: AuctionStatus | "new"): Set<Field> {
  if (status === "new" || status === "draft" || status === "scheduled") return new Set(ALL_FIELDS);
  if (status === "live") return new Set<Field>(["description", "category", "item_condition"]);
  return new Set();
}

const CONDITIONS = ["New", "Used - Excellent", "Used - Good", "Used - Fair", "Restored", "For parts"];

interface FormState {
  title: string;
  description: string;
  category: string;
  item_condition: string;
  starting_price: string;
  reserve_price: string;
  start_time: string;
  end_time: string;
  show_bid_count: boolean;
}

/** Text fields an assistant (AI Listing Studio) may pre-fill on the CREATE form. */
export interface ListingPrefill {
  title?: string;
  description?: string;
  category?: string;
  item_condition?: string | null;
}

function initialState(a?: AuctionAdminDetail, prefill?: ListingPrefill): FormState {
  if (!a) {
    const start = new Date(Date.now() + 60 * 60 * 1000);
    start.setMinutes(0, 0, 0);
    const end = new Date(start.getTime() + 3 * 24 * 60 * 60 * 1000);
    return {
      title: prefill?.title ?? "", description: prefill?.description ?? "", category: prefill?.category ?? "",
      item_condition: prefill?.item_condition ?? "", starting_price: "", reserve_price: "",
      start_time: isoToLocalInput(start.toISOString()), end_time: isoToLocalInput(end.toISOString()),
      show_bid_count: true,
    };
  }
  return {
    title: a.title, description: a.description, category: a.category, item_condition: a.item_condition ?? "",
    starting_price: paiseToRupeesInput(a.starting_price), reserve_price: paiseToRupeesInput(a.reserve_price),
    start_time: isoToLocalInput(a.start_time), end_time: isoToLocalInput(a.end_time),
    show_bid_count: a.show_bid_count,
  };
}

function toInput(s: FormState): { value: Partial<AuctionInput>; errors: Partial<Record<Field, string>> } {
  const errors: Partial<Record<Field, string>> = {};
  const starting = rupeesToPaise(s.starting_price);
  const reserve = rupeesToPaise(s.reserve_price);
  const start = localInputToIso(s.start_time);
  const end = localInputToIso(s.end_time);

  if (s.title.trim().length < 3) errors.title = "Use at least 3 characters.";
  if (!s.category.trim()) errors.category = "Choose or type a category.";
  if (starting === null || Number.isNaN(starting)) errors.starting_price = "Enter an amount like 2500 or 2500.50.";
  if (reserve !== null && Number.isNaN(reserve)) errors.reserve_price = "Enter an amount like 3500, or leave blank.";
  if (starting !== null && reserve !== null && !Number.isNaN(starting) && !Number.isNaN(reserve) && reserve < starting)
    errors.reserve_price = "The reserve cannot be lower than the starting price.";
  if (!start) errors.start_time = "Choose a start time.";
  if (!end) errors.end_time = "Choose an end time.";
  if (start && end && new Date(end) <= new Date(start)) errors.end_time = "The end must be after the start.";

  return {
    errors,
    value: {
      title: s.title.trim(), description: s.description.trim(), category: s.category.trim(),
      item_condition: s.item_condition.trim() || null,
      starting_price: starting ?? undefined, reserve_price: reserve,
      start_time: start ?? undefined, end_time: end ?? undefined, show_bid_count: s.show_bid_count,
    },
  };
}

export interface AuctionFormProps {
  auction?: AuctionAdminDetail;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  /** Create: full input. Edit: only the fields that changed. */
  onSubmit: (values: Partial<AuctionInput>) => void;
  /** Create only: suggested text (remount the form with a new key to apply). */
  prefill?: ListingPrefill;
}

export function AuctionForm({ auction, submitLabel, pending, error, onSubmit, prefill }: AuctionFormProps) {
  const original = useMemo(() => initialState(auction, prefill), [auction, prefill]);
  const [state, setState] = useState<FormState>(original);
  const [clientErrors, setClientErrors] = useState<Partial<Record<Field, string>>>({});
  const editable = editableFields(auction?.status ?? "new");
  const tz = useMemo(() => localTimezoneLabel(), []);

  const apiError = error instanceof ApiError ? error : null;
  const serverErrors = apiError?.fieldErrors ?? {};
  const fieldError = (f: Field) => clientErrors[f] ?? serverErrors[f];
  const dirtyFields = (Object.keys(state) as (keyof FormState)[]).filter((k) => state[k] !== original[k]);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setState((s) => ({ ...s, [key]: value }));
    setClientErrors((e) => ({ ...e, [key]: undefined }));
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    const { value, errors } = toInput(state);
    const relevant = Object.fromEntries(
      Object.entries(errors).filter(([f]) => editable.has(f as Field) && (!auction || dirtyFields.includes(f as keyof FormState))),
    );
    setClientErrors(relevant);
    if (Object.keys(relevant).length) return;
    if (!auction) return onSubmit(value);
    const changes = Object.fromEntries(
      dirtyFields.filter((f) => editable.has(f)).map((f) => [f, value[f]]),
    ) as Partial<AuctionInput>;
    onSubmit(changes);
  }

  const lockNote = (f: Field) =>
    auction && !editable.has(f) ? (
      <span className="inline-flex items-center gap-1 text-xs font-normal text-muted-foreground">
        <Lock className="size-3" aria-hidden /> locked
      </span>
    ) : null;

  const field = (f: Field, label: string, control: React.ReactNode, hint?: string) => (
    <div className="grid content-start gap-2">
      <Label htmlFor={f} className="justify-between">
        <span>{label}</span>
        {lockNote(f)}
      </Label>
      {control}
      {fieldError(f) ? (
        <p id={`${f}-error`} className="text-xs text-destructive" role="alert">{fieldError(f)}</p>
      ) : hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );

  const common = (f: Field) => ({
    id: f,
    name: f,
    disabled: !editable.has(f) || pending,
    "aria-invalid": Boolean(fieldError(f)) || undefined,
    "aria-describedby": fieldError(f) ? `${f}-error` : undefined,
  });

  return (
    <form onSubmit={handleSubmit} className="grid gap-5" noValidate>
      {apiError && (apiError.problems.length > 0 || !Object.keys(serverErrors).length) && (
        <Alert variant="destructive" role="alert">
          <AlertTitle>{apiError.message}</AlertTitle>
          {apiError.problems.length > 0 && (
            <AlertDescription>
              <ul className="list-disc pl-4">{apiError.problems.map((p) => <li key={p}>{p}</li>)}</ul>
            </AlertDescription>
          )}
        </Alert>
      )}

      <section className="grid gap-5 rounded-sm border border-plinth bg-paper p-5 sm:p-6">
        <h2 className="text-2xl font-medium">Item information</h2>
        {field("title", "Title",
          <Input {...common("title")} value={state.title} maxLength={140} className="h-12 rounded-sm bg-paper"
                 onChange={(e) => set("title", e.target.value)} />)}
        {field("description", "Description",
          <Textarea {...common("description")} value={state.description} maxLength={5000} rows={6}
                    onChange={(e) => set("description", e.target.value)} />,
          `${state.description.trim().length} characters. At least 20 characters are needed to publish.`)}
        <div className="grid gap-5 sm:grid-cols-2">
          {field("category", "Category",
            <>
              <Input {...common("category")} list="category-options" value={state.category} maxLength={60}
                     className="h-12 rounded-sm bg-paper" onChange={(e) => set("category", e.target.value)} />
              <datalist id="category-options">{CATEGORIES.map((c) => <option key={c} value={c} />)}</datalist>
            </>)}
          {field("item_condition", "Condition",
            <>
              <Input {...common("item_condition")} list="condition-options" value={state.item_condition}
                     maxLength={60} className="h-12 rounded-sm bg-paper" onChange={(e) => set("item_condition", e.target.value)} />
              <datalist id="condition-options">{CONDITIONS.map((c) => <option key={c} value={c} />)}</datalist>
            </>, "Optional")}
        </div>
      </section>

      <section className="grid gap-5 rounded-sm border border-plinth bg-paper p-5 sm:p-6">
        <h2 className="text-2xl font-medium">Pricing (₹)</h2>
        <div className="grid gap-5 sm:grid-cols-2">
          {field("starting_price", "Starting price",
            <Input {...common("starting_price")} inputMode="decimal" placeholder="2500" value={state.starting_price}
                   className="h-12 rounded-sm bg-paper tabular-nums" onChange={(e) => set("starting_price", e.target.value)} />,
            "Minimum acceptable sealed bid. Shown to bidders.")}
          {field("reserve_price", "Reserve price · confidential",
            <Input {...common("reserve_price")} inputMode="decimal" placeholder="Optional" value={state.reserve_price}
                   className="h-12 rounded-sm bg-paper tabular-nums" onChange={(e) => set("reserve_price", e.target.value)} />,
            "Never shown to bidders. If no bid reaches it, the item is not sold.")}
        </div>
      </section>

      <section className="grid gap-5 rounded-sm border border-plinth bg-paper p-5 sm:p-6">
        <h2 className="text-2xl font-medium">Schedule ({tz})</h2>
        <div className="grid gap-5 sm:grid-cols-2">
          {field("start_time", "Bidding opens",
            <Input {...common("start_time")} type="datetime-local" value={state.start_time} className="h-12 rounded-sm bg-paper"
                   onChange={(e) => set("start_time", e.target.value)} />)}
          {field("end_time", "Bidding closes",
            <Input {...common("end_time")} type="datetime-local" value={state.end_time} className="h-12 rounded-sm bg-paper"
                   onChange={(e) => set("end_time", e.target.value)} />,
            "Closing must be between 5 minutes and 30 days after opening. The server clock enforces the schedule.")}
        </div>
      </section>

      <section className="grid gap-5 rounded-sm border border-plinth bg-paper p-5 sm:p-6">
        <h2 className="text-2xl font-medium">Sealed-bid visibility</h2>
        <label className={cn("flex items-start justify-between gap-4", !editable.has("show_bid_count") && "opacity-60")}>
          <span className="grid gap-1 text-sm">
            <span className="text-base font-medium">Show the number of sealed bids</span>
            <span className="text-muted-foreground">Bidders see how many bids exist. Amounts are never shown.</span>
          </span>
          <Switch checked={state.show_bid_count} disabled={!editable.has("show_bid_count") || pending}
                  onCheckedChange={(checked) => set("show_bid_count", checked)} className="mt-1" />
        </label>
      </section>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" className="h-12 rounded-sm px-6" disabled={pending || (auction && dirtyFields.length === 0)}>
          {pending ? "Saving…" : submitLabel}
        </Button>
        {auction && dirtyFields.length > 0 && !pending && (
          <Button type="button" variant="ghost" onClick={() => { setState(original); setClientErrors({}); }}>
            Discard changes
          </Button>
        )}
        {auction && editable.size > 0 && <p className="text-sm text-muted-foreground">Only saved details are used when scheduling.</p>}
        {auction && editable.size === 0 && (
          <p className="text-sm text-muted-foreground">This auction is {auction.status} and can no longer be edited.</p>
        )}
      </div>
    </form>
  );
}
