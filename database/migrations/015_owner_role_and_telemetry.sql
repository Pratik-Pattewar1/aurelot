-- =============================================================================
-- 015_owner_role_and_telemetry.sql
-- 1. 'owner': the highest application role (a superset of admin in the API).
--    Assigned only server-side (backend/scripts/promote_owner.py); clients have no
--    privilege on profiles.role, so nobody can promote themselves.
-- 2. page_views: privacy-preserving first-party traffic analytics. A random
--    browser-generated visitor id (no user id, no IP, no user agent stored),
--    normalised route pattern only. Do-Not-Track is honoured client-side.
-- 3. ai_usage: one row per AI provider call or cache hit, with token counts taken
--    from the provider's own usage metadata (NULL when the provider reported none).
-- Both tables are backend-only: RLS enabled, every client grant revoked.
-- =============================================================================

alter type public.app_role add value if not exists 'owner';

create table public.page_views (
  id           bigint generated always as identity primary key,
  occurred_at  timestamptz not null default now(),
  route        text not null check (char_length(route) between 1 and 120 and route like '/%'),
  visitor_id   uuid not null,
  signed_in    boolean not null default false,
  referrer     text check (referrer is null or char_length(referrer) <= 120)  -- external host only
);
create index page_views_time_idx on public.page_views (occurred_at);
create index page_views_visitor_idx on public.page_views (visitor_id, occurred_at);

create table public.ai_usage (
  id              bigint generated always as identity primary key,
  occurred_at     timestamptz not null default now(),
  provider        text not null check (provider in ('gemini', 'groq', 'cache')),
  model           text not null check (char_length(model) <= 80),
  task            text not null check (char_length(task) <= 80),
  status          text not null check (status in ('ok', 'cache_hit', 'rate_limited', 'quota_exhausted', 'timeout',
                                                  'upstream_error', 'invalid_response', 'rejected')),
  input_tokens    integer check (input_tokens is null or input_tokens >= 0),
  output_tokens   integer check (output_tokens is null or output_tokens >= 0),
  thinking_tokens integer check (thinking_tokens is null or thinking_tokens >= 0),
  total_tokens    integer check (total_tokens is null or total_tokens >= 0),
  latency_ms      integer check (latency_ms is null or latency_ms >= 0),
  retry_after_s   integer check (retry_after_s is null or retry_after_s >= 0),   -- from the provider's 429 RetryInfo
  quota_id        text check (quota_id is null or char_length(quota_id) <= 200) -- from the provider's 429 QuotaFailure
);
create index ai_usage_time_idx on public.ai_usage (occurred_at);

alter table public.page_views enable row level security;
alter table public.ai_usage   enable row level security;
revoke all on public.page_views from anon, authenticated;
revoke all on public.ai_usage   from anon, authenticated;
