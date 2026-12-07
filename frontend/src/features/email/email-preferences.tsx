"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { toast } from "sonner";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { authedApi } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";

export interface EmailPreferences {
  essential: string[];
  optional: { key: string; label: string; description: string; enabled: boolean }[];
}

const KEY = ["me", "email-preferences"] as const;

/** Account settings: essential emails are listed (always on); optional categories are switches. */
export function EmailPreferencesSection() {
  const qc = useQueryClient();
  const { data, error, isPending, refetch } = useQuery({
    queryKey: KEY, queryFn: () => authedApi<EmailPreferences>("/me/email-preferences"),
  });
  const save = useMutation({
    mutationFn: ({ key, enabled }: { key: string; enabled: boolean }) =>
      authedApi<EmailPreferences>("/me/email-preferences", { method: "PATCH", body: JSON.stringify({ [key]: enabled }) }),
    onMutate: async ({ key, enabled }) => {
      await qc.cancelQueries({ queryKey: KEY });
      const previous = qc.getQueryData<EmailPreferences>(KEY);
      if (previous) {
        qc.setQueryData<EmailPreferences>(KEY, {
          ...previous, optional: previous.optional.map((o) => (o.key === key ? { ...o, enabled } : o)),
        });
      }
      return { previous };
    },
    onSuccess: (next, { enabled }) => {
      qc.setQueryData(KEY, next);
      toast.success(enabled ? "Email category switched on" : "Email category switched off");
    },
    onError: (e, _vars, ctx) => {
      if (ctx?.previous) qc.setQueryData(KEY, ctx.previous);
      toast.error(e instanceof ApiError ? e.message : "Could not save your email preferences");
    },
  });

  return (
    <section id="email-preferences" aria-labelledby="email-preferences-title"
             className="grid scroll-mt-24 gap-5 rounded-sm border border-plinth bg-paper p-6">
      <div className="grid gap-1">
        <h2 id="email-preferences-title" className="font-heading text-2xl">Email preferences</h2>
        <p className="text-sm text-muted-foreground">
          Choose which optional emails you receive. AURELOT emails never contain bid amounts.
        </p>
      </div>
      {isPending ? <Skeleton className="h-40 rounded-sm" />
        : error ? <ErrorState error={error} onRetry={() => refetch()} />
        : (
          <>
            <div className="grid gap-3">
              <h3 className="font-mono text-xs uppercase tracking-wider text-muted-foreground">Always sent</h3>
              <ul className="grid gap-2">
                {data.essential.map((label) => (
                  <li key={label} className="flex items-start gap-3 border border-plinth p-3 text-sm">
                    <Lock aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                    <span className="grid gap-0.5">
                      <span>{label}</span>
                      <span className="text-xs text-muted-foreground">Essential · cannot be switched off</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            {data.optional.length > 0 && (
              <div className="grid gap-3">
                <h3 className="font-mono text-xs uppercase tracking-wider text-muted-foreground">Optional</h3>
                <ul className="grid gap-2">
                  {data.optional.map((o) => {
                    const id = `email-pref-${o.key}`;
                    return (
                      <li key={o.key} className="flex items-start justify-between gap-4 border border-plinth p-3">
                        <label htmlFor={id} className="grid cursor-pointer gap-0.5 text-sm">
                          <span className="font-medium">{o.label}</span>
                          <span id={`${id}-desc`} className="text-xs text-muted-foreground">{o.description}</span>
                        </label>
                        <Switch id={id} checked={o.enabled} aria-describedby={`${id}-desc`}
                                disabled={save.isPending && save.variables?.key === o.key}
                                onCheckedChange={(enabled) => save.mutate({ key: o.key, enabled })}
                                className="mt-0.5" />
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
          </>
        )}
    </section>
  );
}
