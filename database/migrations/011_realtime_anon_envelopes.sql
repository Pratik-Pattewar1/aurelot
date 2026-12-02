-- =============================================================================
-- 011_realtime_anon_envelopes.sql
-- Close a Realtime metadata side channel found in testing:
--   An anonymous subscriber (no table privilege) received an EMPTY envelope with
--   "Error 401: Unauthorized" for every INSERT on notifications / auction_events,
--   revealing THAT and WHEN a change happened (no row content leaked).
-- Fix: give anon the table privilege but keep ZERO RLS policies for anon, so
-- Postgres filters every row out silently (same as for other users' rows).
-- Net access for anon is unchanged: queries return no rows.
-- =============================================================================

grant select on public.notifications  to anon;
grant select on public.auction_events to anon;

-- Policies remain authenticated-only (no anon policy exists or is added):
--   notifications_select_own        -> to authenticated using (user_id = auth.uid())
--   auction_events_select_signed_in -> to authenticated using (true)
