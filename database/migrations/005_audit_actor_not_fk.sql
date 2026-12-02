-- =============================================================================
-- 005_audit_actor_not_fk.sql
-- Resolve a contradiction between migrations 001 and the append-only trigger:
--
--   audit_logs.actor_id -> profiles(id) ON DELETE SET NULL
--   + "audit_logs is append-only" trigger
--   = deleting ANY user who ever performed an audited action fails, because
--     the cascade tries to UPDATE append-only rows.
--
-- An audit trail must keep WHO acted even after the account is gone, so the
-- actor id becomes a recorded value rather than a live reference. RLS, grants
-- and the append-only trigger are unchanged.
-- =============================================================================

alter table public.audit_logs drop constraint audit_logs_actor_id_fkey;

create index if not exists audit_logs_actor_idx on public.audit_logs (actor_id);

comment on column public.audit_logs.actor_id is
  'Profile id of the actor at the time of the action (null = system/scheduler). '
  'Deliberately not a foreign key: the log is append-only and must retain the '
  'actor id after an account is deleted.';
