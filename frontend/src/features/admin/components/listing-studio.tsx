"use client";

import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, ImagePlus, Loader2, Sparkles, Wand2, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import type { ListingPrefill } from "./auction-form";

export interface ListingSuggestion {
  source: "gemini" | "template";
  model: string | null;
  cached: boolean;
  fallback_reason: string | null;
  title: string;
  description: string;
  category: string | null;
  item_condition: string | null;
  tags: string[];
  attributes: { name: string; value: string; confidence: "high" | "medium" | "low" }[];
  identification_confidence: "high" | "medium" | "low" | null;
  uncertainty_notes: string;
  is_sellable_item: boolean;
  image_facts: { width: number; height: number; orientation: string; dominant_colours: string[] };
}

const REASONS: Record<string, string> = {
  not_configured: "AI is not configured on the server",
  circuit_open: "the AI service is cooling down after errors",
  rate_limited: "the AI service is rate-limiting requests",
  quota_exhausted: "the AI quota is used up for now",
  timeout: "the AI service timed out",
  upstream_error: "the AI service is unavailable",
  invalid_response: "the AI returned an unusable answer",
  budget_limit: "today's free AI allowance has been used (no paid requests are made)",
};

const CONFIDENCE_STYLE = {
  high: "bg-success/12 text-success ring-success/25",
  medium: "bg-brass/15 text-brass-foreground ring-brass/30 dark:text-brass",
  low: "bg-destructive/10 text-destructive ring-destructive/25",
} as const;

/**
 * AI Listing Studio: photo -> editable suggestions. It never saves or publishes:
 * the admin applies suggestions to the form, edits them, and saves explicitly.
 */
export function ListingStudio({ onApply, onPhoto }: {
  onApply: (prefill: ListingPrefill) => void;
  onPhoto: (file: File | null) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const suggest = useMutation({
    mutationFn: (photo: File) => {
      const form = new FormData();
      form.append("file", photo);
      return authedApi<ListingSuggestion>("/admin/ai/listing-suggestions", { method: "POST", body: form });
    },
  });
  const s = suggest.data;

  function choose(f: File | undefined) {
    if (!f) return;
    // Quick client-side check for a clear message; the server re-validates the actual bytes.
    if (!["image/jpeg", "image/png", "image/webp"].includes(f.type)) {
      setFileError(`${f.name} is not a JPEG, PNG or WebP image.`);
      return;
    }
    if (f.size > 5 * 1024 * 1024) {
      setFileError(`${f.name} is larger than 5 MB.`);
      return;
    }
    setFileError(null);
    setFile(f);
    onPhoto(f);
    suggest.reset();
  }

  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10 sm:p-8" aria-labelledby="studio-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid gap-1">
          <h2 id="studio-title" className="flex items-center gap-2 font-heading text-2xl">
            <Sparkles className="size-5 text-brass" aria-hidden /> AI Listing Studio
          </h2>
          <p className="max-w-xl text-sm text-muted-foreground">
            Add a photo and get a suggested title, description and category. Nothing is saved until you review the form below and click Save draft.
          </p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-[180px_minmax(0,1fr)]">
        <div className="relative grid aspect-square place-items-center overflow-hidden rounded-xl border border-dashed bg-muted/40">
          {preview ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element -- local object URL preview */}
              <img src={preview} alt="Selected item" className="size-full object-cover" />
              <Button type="button" size="icon-sm" variant="secondary" aria-label="Remove photo"
                      className="absolute right-2 top-2" onClick={() => { setFile(null); onPhoto(null); suggest.reset(); }}>
                <X aria-hidden />
              </Button>
            </>
          ) : (
            <button type="button" onClick={() => inputRef.current?.click()}
                    className="grid justify-items-center gap-1 p-4 text-center text-xs text-muted-foreground hover:text-foreground">
              <ImagePlus className="size-6" aria-hidden /> Choose a photo
            </button>
          )}
          <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1}
                 onChange={(e) => { choose(e.target.files?.[0]); e.target.value = ""; }} />
        </div>

        <div className="grid min-w-0 content-start gap-3">
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={() => inputRef.current?.click()}>
              <ImagePlus aria-hidden /> {file ? "Change photo" : "Choose photo"}
            </Button>
            <Button type="button" disabled={!file || suggest.isPending} aria-describedby="studio-hint"
                    onClick={() => file && suggest.mutate(file)}>
              {suggest.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Wand2 aria-hidden />}
              {suggest.isPending ? "Analysing photo…" : "Generate suggestions"}
            </Button>
          </div>

          <p id="studio-hint" className="text-xs text-muted-foreground">
            {file
              ? `Ready: ${file.name}. The photo is sent only to our server's AI service; it is not saved or published.`
              : "Choose a photo of the item first (JPEG, PNG or WebP, up to 5 MB). Generate suggestions becomes available once a photo is selected."}
          </p>
          {fileError && <p className="text-sm text-destructive" role="alert">{fileError}</p>}

          {suggest.error && (
            <p className="text-sm text-destructive" role="alert">
              {suggest.error instanceof ApiError ? suggest.error.message : "Could not analyse the photo."} You can fill in the form manually.
            </p>
          )}

          {s && (
            <div className="grid min-w-0 gap-3 rounded-xl bg-muted/40 p-4 text-sm" aria-live="polite">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full bg-background px-2 py-0.5 ring-1 ring-foreground/10">
                  {s.source === "gemini" ? `AI · ${s.model}${s.cached ? " · cached" : ""}` : "Template (AI unavailable)"}
                </span>
                {s.identification_confidence && (
                  <span className={cn("rounded-full px-2 py-0.5 ring-1 ring-inset", CONFIDENCE_STYLE[s.identification_confidence])}>
                    {s.identification_confidence} confidence
                  </span>
                )}
                {s.category && <span className="rounded-full bg-background px-2 py-0.5 ring-1 ring-foreground/10">{s.category}</span>}
              </div>

              {s.source === "template" && (
                <p className="flex items-start gap-2 text-muted-foreground">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-brass" aria-hidden />
                  AI suggestions are unavailable because {REASONS[s.fallback_reason ?? ""] ?? "of a temporary problem"}. A writing template was prepared instead.
                </p>
              )}
              {!s.is_sellable_item && (
                <p className="flex items-start gap-2 text-destructive">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> The photo may not show a sellable item.
                </p>
              )}
              {s.title && <p className="font-medium break-words">{s.title}</p>}
              {s.uncertainty_notes && (
                <p className="text-xs text-muted-foreground"><strong className="font-medium">Uncertain:</strong> {s.uncertainty_notes}</p>
              )}
              {s.tags.length > 0 && (
                <div className="flex flex-wrap gap-1.5">{s.tags.map((t) => (
                  <span key={t} className="rounded-md bg-background px-1.5 py-0.5 text-xs ring-1 ring-foreground/10">#{t}</span>
                ))}</div>
              )}
              {s.attributes.length > 0 && (
                <dl className="grid gap-1 text-xs">
                  {s.attributes.map((a) => (
                    <div key={a.name + a.value} className="flex flex-wrap gap-x-2">
                      <dt className="text-muted-foreground">{a.name}</dt>
                      <dd className="min-w-0 break-words">{a.value} <span className="text-muted-foreground">({a.confidence})</span></dd>
                    </div>
                  ))}
                </dl>
              )}
              <div className="flex flex-wrap gap-2 pt-1">
                <Button type="button" size="sm" onClick={() => onApply({
                  title: s.title || undefined, description: s.description,
                  category: s.category ?? undefined, item_condition: s.item_condition,
                })}>
                  Use these suggestions
                </Button>
                <span className="self-center text-xs text-muted-foreground">You can edit everything before saving.</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
