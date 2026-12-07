"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { toast } from "sonner";

import { useMe } from "@/features/auth/hooks/use-me";
import { describeNotification } from "@/features/bidding/components/notification-bell";
import type { AppNotification } from "@/features/bidding/api";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

/**
 * One Supabase Realtime channel per signed-in user:
 *   * notifications (filtered to this user; RLS enforces it server-side too)
 *   * auction_events (public status changes; safe columns only)
 * Payloads are only used as SIGNALS: data is re-fetched through FastAPI, the
 * single source of truth. bids/bid_events are never published.
 */
export function RealtimeBridge() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const userId = me?.id;

  useEffect(() => {
    if (!userId) return;
    const supabase = getSupabaseBrowserClient();
    let channel: ReturnType<typeof supabase.channel> | null = null;
    let cancelled = false;

    (async () => {
      const { data } = await supabase.auth.getSession();
      if (cancelled || !data.session) return;
      await supabase.realtime.setAuth(data.session.access_token); // subscribe as this user (RLS)
      channel = supabase
        .channel(`user-feed-${userId}`)
        .on("postgres_changes",
          { event: "INSERT", schema: "public", table: "notifications", filter: `user_id=eq.${userId}` },
          (payload) => {
            const n = payload.new as AppNotification;
            void qc.invalidateQueries({ queryKey: ["notifications"] });
            toast(describeNotification(n));
          })
        .on("postgres_changes",
          { event: "UPDATE", schema: "public", table: "notifications", filter: `user_id=eq.${userId}` },
          () => void qc.invalidateQueries({ queryKey: ["notifications"] }))
        .on("postgres_changes",
          { event: "INSERT", schema: "public", table: "auction_events" },
          (payload) => {
            const id = String((payload.new as { auction_id?: string }).auction_id ?? "");
            void qc.invalidateQueries({ queryKey: ["auctions"] });             // marketplace + detail
            void qc.invalidateQueries({ queryKey: ["admin", "auctions"] });    // control room + editor
            if (id) {
              void qc.invalidateQueries({ queryKey: ["results", id] });
              void qc.invalidateQueries({ queryKey: ["bids", "mine", id] });
            }
            void qc.invalidateQueries({ queryKey: ["bids", "list"] });            // My Bids (status, results)
          })
        .subscribe();
    })();

    return () => {
      cancelled = true;
      if (channel) void supabase.removeChannel(channel);
    };
  }, [qc, userId]);

  return null;
}
