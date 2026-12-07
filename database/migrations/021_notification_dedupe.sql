-- =============================================================================
-- 021_notification_dedupe.sql
-- Exactly-once delivery for event notifications.
--
--   * notifications.dedupe_key: an optional, stable key naming the event a row is
--     about (e.g. 'reminder.closing:<auction id>'). The same key can exist at most
--     once PER USER, enforced by a partial unique index, so a retried transaction,
--     a second scheduler worker or a re-run tick can never notify twice. Writers use
--     "on conflict (user_id, dedupe_key) where dedupe_key is not null do nothing".
--   * The key only ever names the recipient's own event or a public auction id;
--     it never contains an amount, a commitment or another user's id.
--   * Additive only: NULL for every existing row (those keep their old behaviour).
--     RLS, grants and the Realtime publication are unchanged: users still read
--     only their own rows and may only set read_at.
--   * Index supporting the closing-reminder sweep (live auctions by end_time) is
--     already provided by auctions_status_end_time_idx (001).
-- =============================================================================

alter table public.notifications
  add column dedupe_key text check (dedupe_key is null or char_length(dedupe_key) between 3 and 200);

create unique index notifications_user_dedupe_uidx
  on public.notifications (user_id, dedupe_key)
  where dedupe_key is not null;

comment on column public.notifications.dedupe_key is
  'Optional event key; unique per user. Prevents duplicate notifications for the same event.';
