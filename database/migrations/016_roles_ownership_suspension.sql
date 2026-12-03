-- =============================================================================
-- 016_roles_ownership_suspension.sql
-- Role model (bidder | admin | owner), per-admin auction ownership, Owner-managed
-- suspension, registration context and AI quota controls.
--
-- Nothing here changes the sealed-bid rules (006/007): the new triggers only ADD
-- refusals. Existing rows are preserved; no grant is added to client roles.
-- =============================================================================

-- 1. Self-service account type at sign-up: only 'bidder' or 'admin', decided by
--    this SECURITY DEFINER trigger. 'owner' (and any other value, including a
--    forged "role" key) can never be obtained from user metadata.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, full_name, role)
  values (
    new.id,
    left(btrim(coalesce(new.raw_user_meta_data ->> 'full_name', '')), 120),
    case when new.raw_user_meta_data ->> 'account_type' = 'admin'
         then 'admin'::public.app_role else 'bidder'::public.app_role end
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

-- 2. Exactly one Owner can ever exist.
create unique index profiles_single_owner_uidx on public.profiles ((true)) where role = 'owner';

-- 3. Suspension metadata + the Owner can never be suspended.
alter table public.profiles
  add column suspended_at      timestamptz,
  add column suspended_by      uuid,
  add column suspension_reason text check (suspension_reason is null or char_length(suspension_reason) <= 500);

create function public.guard_profile_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.is_suspended and new.role = 'owner' then
    raise exception 'The Owner account cannot be suspended' using errcode = 'check_violation';
  end if;
  if new.role = 'owner' and old.role is distinct from 'owner' and old.is_suspended then
    raise exception 'A suspended account cannot become Owner' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

create trigger profiles_guard_update
  before update on public.profiles
  for each row execute function public.guard_profile_update();

create function public.guard_owner_delete()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if old.role = 'owner' then
    raise exception 'The Owner account cannot be deleted' using errcode = 'check_violation';
  end if;
  return old;
end;
$$;

create trigger profiles_guard_owner_delete
  before delete on public.profiles
  for each row execute function public.guard_owner_delete();

-- Suspension / activation history (append-only, backend-only).
create table public.account_status_events (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references public.profiles (id) on delete cascade,
  action      text not null check (action in ('suspended', 'activated')),
  reason      text check (reason is null or char_length(reason) <= 500),
  actor_id    uuid,
  created_at  timestamptz not null default now()
);
create index account_status_events_user_idx on public.account_status_events (user_id, created_at);

-- 4. Only active bidders can hold bids (admins and the owner can never bid),
--    enforced in the database in addition to FastAPI. Separate from (and in
--    addition to) the sealed-bid guard from 006, which is unchanged.
create function public.guard_bid_bidder_role()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_role public.app_role;
  v_suspended boolean;
begin
  select role, is_suspended into v_role, v_suspended from public.profiles where id = new.bidder_id;
  if v_role is distinct from 'bidder' then
    raise exception 'Only bidder accounts can place bids' using errcode = 'check_violation';
  end if;
  if v_suspended then
    raise exception 'Suspended accounts cannot bid' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

create trigger bids_guard_bidder_role
  before insert on public.bids
  for each row execute function public.guard_bid_bidder_role();

-- 5. Auction ownership. Only an active admin/owner can create an auction, and
--    when the backend identifies the acting account for a transaction
--    (set_config('app.actor_id', ..., true)), only the auction's creator may
--    change or delete it or its photos. System jobs (scheduler, reveal engine)
--    do not set an actor and keep working.
create function public.guard_auction_creator()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_role public.app_role;
  v_suspended boolean;
begin
  select role, is_suspended into v_role, v_suspended from public.profiles where id = new.created_by;
  if v_role not in ('admin', 'owner') or v_suspended then
    raise exception 'Only active administrators can create auctions' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

create trigger auctions_guard_creator
  before insert on public.auctions
  for each row execute function public.guard_auction_creator();

create function public.guard_auction_actor()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_actor text := nullif(current_setting('app.actor_id', true), '');
  v_owner uuid;
begin
  if v_actor is null then
    return coalesce(new, old);
  end if;
  if tg_table_name = 'auctions' then
    v_owner := coalesce(old.created_by, new.created_by);
    if tg_op = 'UPDATE' and new.created_by is distinct from old.created_by then
      raise exception 'Auction ownership cannot be transferred' using errcode = 'check_violation';
    end if;
  else
    select a.created_by into v_owner from public.auctions a where a.id = coalesce(new.auction_id, old.auction_id);
  end if;
  if v_owner is distinct from v_actor::uuid then
    raise exception 'Only the administrator who created this auction can change it' using errcode = 'insufficient_privilege';
  end if;
  return coalesce(new, old);
end;
$$;

create trigger auctions_guard_actor
  before update or delete on public.auctions
  for each row execute function public.guard_auction_actor();

create trigger auction_images_guard_actor
  before insert or update or delete on public.auction_images
  for each row execute function public.guard_auction_actor();

-- 6. Registration context (Owner-only via the backend): the IP address the
--    backend observed at the first authenticated request after sign-up, and an
--    APPROXIMATE location from IP geolocation. Never GPS, never a street address.
create table public.registration_context (
  user_id      uuid primary key references public.profiles (id) on delete cascade,
  ip_address   inet,
  observed_at  timestamptz not null default now(),
  city         text check (city is null or char_length(city) <= 120),
  region       text check (region is null or char_length(region) <= 120),
  country      text check (country is null or char_length(country) <= 120),
  geo_status   text not null check (geo_status in ('ok', 'private_ip', 'lookup_failed', 'disabled', 'not_captured')),
  geo_source   text check (geo_source is null or char_length(geo_source) <= 60)
);

-- 7. AI quota controls and provider-reported rate-limit state.
alter table public.ai_usage drop constraint ai_usage_status_check;
alter table public.ai_usage add constraint ai_usage_status_check
  check (status in ('ok', 'cache_hit', 'rate_limited', 'quota_exhausted', 'timeout', 'upstream_error',
                    'invalid_response', 'rejected', 'budget_blocked'));
alter table public.ai_usage
  add column rl_limit_requests      integer,   -- provider response header (GroqCloud: requests per day)
  add column rl_remaining_requests  integer,
  add column rl_reset_requests      text check (rl_reset_requests is null or char_length(rl_reset_requests) <= 40),
  add column rl_limit_tokens        integer,   -- provider response header (GroqCloud: tokens per minute)
  add column rl_remaining_tokens    integer;

create table public.ai_quota_settings (
  provider             text primary key check (provider in ('gemini', 'groq')),
  daily_request_limit  integer check (daily_request_limit is null or daily_request_limit > 0),
  note                 text check (note is null or char_length(note) <= 300),
  updated_by           uuid,
  updated_at           timestamptz not null default now()
);

create table public.ai_quota_alerts (
  provider   text not null,
  day        date not null,
  threshold  integer not null check (threshold in (70, 85, 95, 100)),
  created_at timestamptz not null default now(),
  primary key (provider, day, threshold)
);

-- Backend-only tables: RLS on, no client grants.
alter table public.account_status_events enable row level security;
alter table public.registration_context  enable row level security;
alter table public.ai_quota_settings     enable row level security;
alter table public.ai_quota_alerts       enable row level security;
revoke all on public.account_status_events, public.registration_context,
              public.ai_quota_settings, public.ai_quota_alerts from anon, authenticated;
-- profiles keeps its existing RLS: a signed-in user can read only their OWN row (incl. their own suspension note).
