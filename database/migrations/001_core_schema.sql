-- =============================================================================
-- 001_core_schema.sql
-- Core tables for the Silent Bid Network.
--
-- Conventions
--   * Money is stored as BIGINT in minor units (paise for INR). Never floats.
--   * All timestamps are timestamptz; the database clock is the authority.
--   * Identity comes from Supabase Auth (auth.users); roles live in profiles.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Enumerated types
-- ---------------------------------------------------------------------------
create type public.app_role as enum ('bidder', 'admin');

create type public.auction_status as enum (
  'draft',      -- being prepared by an admin; invisible to bidders
  'scheduled',  -- published, not yet accepting bids
  'live',       -- accepting sealed bids
  'closing',    -- locked: no more bids, winner computation in progress
  'closed',     -- winner determined and results published
  'cancelled'   -- withdrawn by an admin
);

-- ---------------------------------------------------------------------------
-- Shared trigger: keep updated_at current
-- ---------------------------------------------------------------------------
create function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------
-- profiles: one row per auth user. The ONLY source of truth for roles.
-- (Never trust auth.users.raw_user_meta_data for roles: users can edit it.)
-- ---------------------------------------------------------------------------
create table public.profiles (
  id            uuid primary key references auth.users (id) on delete cascade,
  full_name     text not null default '' check (char_length(full_name) <= 120),
  role          public.app_role not null default 'bidder',
  is_suspended  boolean not null default false,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- auctions
-- ---------------------------------------------------------------------------
create table public.auctions (
  id              uuid primary key default gen_random_uuid(),
  created_by      uuid not null references public.profiles (id) on delete restrict,
  title           text not null check (char_length(title) between 3 and 140),
  description     text not null default '' check (char_length(description) <= 5000),
  category        text not null default 'general' check (char_length(category) <= 60),
  item_condition  text check (char_length(item_condition) <= 60),
  starting_price  bigint not null check (starting_price >= 0),
  -- Reserve price is confidential to admins; never returned to bidders.
  reserve_price   bigint check (reserve_price is null or reserve_price >= starting_price),
  currency        char(3) not null default 'INR',
  start_time      timestamptz not null,
  end_time        timestamptz not null,
  status          public.auction_status not null default 'draft',
  show_bid_count  boolean not null default true,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint auctions_time_window check (end_time > start_time)
);

create index auctions_status_end_time_idx on public.auctions (status, end_time);
create index auctions_created_by_idx on public.auctions (created_by);

create trigger auctions_set_updated_at
  before update on public.auctions
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- auction_images: files live in Supabase Storage; we store the object path.
-- ---------------------------------------------------------------------------
create table public.auction_images (
  id            uuid primary key default gen_random_uuid(),
  auction_id    uuid not null references public.auctions (id) on delete cascade,
  storage_path  text not null check (char_length(storage_path) <= 512),
  alt_text      text not null default '' check (char_length(alt_text) <= 300),
  is_primary    boolean not null default false,
  sort_order    integer not null default 0,
  created_at    timestamptz not null default now()
);

create index auction_images_auction_idx on public.auction_images (auction_id, sort_order);
-- At most one primary image per auction.
create unique index auction_images_one_primary_idx
  on public.auction_images (auction_id) where is_primary;

-- ---------------------------------------------------------------------------
-- bids: ONE sealed bid per (auction, bidder); revisions overwrite it and are
-- recorded in bid_events. Amounts are stored ONLY as ciphertext until closure.
-- The bidding protocol itself (commitment + AES-GCM) is implemented in Phase 2;
-- the table shape is fixed now so security policies can be applied up front.
-- ---------------------------------------------------------------------------
create table public.bids (
  id                   uuid primary key default gen_random_uuid(),
  auction_id           uuid not null references public.auctions (id) on delete restrict,
  bidder_id            uuid not null references public.profiles (id) on delete restrict,
  ciphertext           bytea not null,
  iv                   bytea not null,
  key_version          smallint not null check (key_version >= 1),
  -- SHA-256(auction_id || bidder_id || amount || nonce), lowercase hex.
  commitment           char(64) not null check (commitment ~ '^[0-9a-f]{64}$'),
  revision             integer not null default 1 check (revision >= 1),
  submitted_at         timestamptz not null default now(),
  -- Populated only by the closure process, after the auction is locked.
  revealed_amount      bigint check (revealed_amount is null or revealed_amount >= 0),
  commitment_verified  boolean,
  constraint bids_one_per_bidder unique (auction_id, bidder_id)
);

create index bids_auction_idx on public.bids (auction_id);

-- ---------------------------------------------------------------------------
-- bid_events: append-only history of every submission/revision.
-- Contains NO amounts, only the per-revision commitment and metadata.
-- ---------------------------------------------------------------------------
create table public.bid_events (
  id          bigint generated always as identity primary key,
  bid_id      uuid not null references public.bids (id) on delete restrict,
  auction_id  uuid not null references public.auctions (id) on delete restrict,
  bidder_id   uuid not null references public.profiles (id) on delete restrict,
  event       text not null check (event in ('submitted', 'revised')),
  revision    integer not null check (revision >= 1),
  commitment  char(64) not null check (commitment ~ '^[0-9a-f]{64}$'),
  ip_hash     text,
  ua_hash     text,
  created_at  timestamptz not null default now()
);

create index bid_events_auction_idx on public.bid_events (auction_id, created_at);

-- ---------------------------------------------------------------------------
-- auction_results: written exactly once by the closure process.
-- ---------------------------------------------------------------------------
create table public.auction_results (
  auction_id        uuid primary key references public.auctions (id) on delete restrict,
  winner_bid_id     uuid references public.bids (id) on delete restrict,
  winner_id         uuid references public.profiles (id) on delete restrict,
  clearing_price    bigint check (clearing_price is null or clearing_price >= 0),
  total_bids        integer not null default 0 check (total_bids >= 0),
  reserve_met       boolean not null default false,
  commitments_root  char(64),
  finalized_at      timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- notifications
-- ---------------------------------------------------------------------------
create table public.notifications (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references public.profiles (id) on delete cascade,
  type        text not null check (char_length(type) <= 60),
  payload     jsonb not null default '{}'::jsonb,
  read_at     timestamptz,
  created_at  timestamptz not null default now()
);

create index notifications_user_idx on public.notifications (user_id, created_at desc);

-- ---------------------------------------------------------------------------
-- audit_logs: append-only. Hash-chain columns are populated from Phase 2.
-- ---------------------------------------------------------------------------
create table public.audit_logs (
  id           bigint generated always as identity primary key,
  actor_id     uuid references public.profiles (id) on delete set null,
  action       text not null check (char_length(action) <= 80),
  entity_type  text not null check (char_length(entity_type) <= 60),
  entity_id    text,
  metadata     jsonb not null default '{}'::jsonb,
  prev_hash    char(64),
  hash         char(64),
  created_at   timestamptz not null default now()
);

create index audit_logs_entity_idx on public.audit_logs (entity_type, entity_id);
create index audit_logs_created_idx on public.audit_logs (created_at);

-- ---------------------------------------------------------------------------
-- Append-only enforcement for evidentiary tables.
-- Blocks UPDATE/DELETE/TRUNCATE for every role, including the backend.
-- ---------------------------------------------------------------------------
create function public.prevent_mutation()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  raise exception 'Table %.% is append-only (% is not allowed)',
    tg_table_schema, tg_table_name, tg_op
    using errcode = 'insufficient_privilege';
end;
$$;

create trigger audit_logs_append_only
  before update or delete on public.audit_logs
  for each row execute function public.prevent_mutation();
create trigger audit_logs_no_truncate
  before truncate on public.audit_logs
  for each statement execute function public.prevent_mutation();

create trigger bid_events_append_only
  before update or delete on public.bid_events
  for each row execute function public.prevent_mutation();
create trigger bid_events_no_truncate
  before truncate on public.bid_events
  for each statement execute function public.prevent_mutation();
