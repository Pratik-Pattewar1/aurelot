-- =============================================================================
-- 009_integrity_monitor.sql
-- Bid Integrity Monitor results. Built ONLY from activity metadata (timing,
-- revisions, account age, participation, keyed device/network fingerprints).
-- Never contains bid amounts, ciphertexts or commitments.
-- Flags are review prompts for humans: no automatic action is ever taken.
-- Synthetic demonstration runs are stored with synthetic = true and use
-- invented subject labels instead of real user ids.
-- Backend-only: RLS enabled, no client grants, no policies.
-- =============================================================================

create type public.integrity_review_status as enum ('open', 'dismissed', 'needs_follow_up');

create table public.integrity_runs (
  id             uuid primary key default gen_random_uuid(),
  synthetic      boolean not null,
  model_version  text not null,
  ran_at         timestamptz not null default now(),
  ran_by         uuid,
  samples        integer not null check (samples >= 0),
  flagged        integer not null check (flagged >= 0),
  metrics        jsonb not null default '{}'::jsonb,   -- evaluation metrics (synthetic) / data notes (live)
  graph          jsonb not null default '{}'::jsonb    -- relationship graph: nodes + edges (no amounts)
);

create index integrity_runs_mode_idx on public.integrity_runs (synthetic, ran_at desc);

create table public.integrity_flags (
  id               uuid primary key default gen_random_uuid(),
  run_id           uuid not null references public.integrity_runs (id) on delete cascade,
  synthetic        boolean not null,
  auction_id       uuid references public.auctions (id) on delete set null,
  bidder_id        uuid references public.profiles (id) on delete set null,
  subject_label    text not null check (char_length(subject_label) <= 120),
  risk_level       text not null check (risk_level in ('low', 'medium', 'high')),
  anomaly_score    real not null check (anomaly_score between 0 and 1),
  indicators       jsonb not null default '[]'::jsonb,
  features         jsonb not null default '{}'::jsonb,
  review_status    public.integrity_review_status not null default 'open',
  resolution_note  text check (char_length(resolution_note) <= 1000),
  reviewed_by      uuid,
  reviewed_at      timestamptz,
  created_at       timestamptz not null default now(),
  constraint integrity_flags_synthetic_subject check (not synthetic or (auction_id is null and bidder_id is null))
);

create index integrity_flags_run_idx on public.integrity_flags (run_id, anomaly_score desc);

alter table public.integrity_runs enable row level security;
alter table public.integrity_flags enable row level security;
revoke all on public.integrity_runs from anon, authenticated;
revoke all on public.integrity_flags from anon, authenticated;
