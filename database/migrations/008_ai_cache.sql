-- =============================================================================
-- 008_ai_cache.sql
-- Cache for AI responses (keyed by SHA-256 of task + prompt + input + schema).
-- Survives restarts, so a demo keeps working from cache if the AI quota runs out.
-- Contains NO bid data (only listing suggestions / analytics narratives).
-- Backend-only: RLS enabled, no client grants, no policies.
-- =============================================================================

create table public.ai_cache (
  key         char(64) primary key check (key ~ '^[0-9a-f]{64}$'),
  task        text not null check (char_length(task) <= 60),
  model       text not null check (char_length(model) <= 80),
  response    jsonb not null,
  created_at  timestamptz not null default now(),
  expires_at  timestamptz not null
);

create index ai_cache_expires_idx on public.ai_cache (expires_at);

alter table public.ai_cache enable row level security;
revoke all on public.ai_cache from anon, authenticated;
