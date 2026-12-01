-- =============================================================================
-- 003_security_policies.sql
-- Row Level Security and privileges for client-facing roles.
--
-- Threat model
--   The Supabase publishable/anon key is PUBLIC (it ships in the browser).
--   Anyone holding it can call the auto-generated REST API as `anon`, and any
--   logged-in user can call it as `authenticated`. Therefore:
--     * Business writes NEVER go through these roles: they go through FastAPI.
--     * Confidential tables are locked twice: no GRANTs and no RLS policies.
--     * Public catalogue data gets read-only access, filtered by RLS.
--   The FastAPI backend connects as the database owner and is the only writer.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. Enable RLS on every table (deny-by-default for client roles).
-- ---------------------------------------------------------------------------
alter table public.profiles         enable row level security;
alter table public.auctions         enable row level security;
alter table public.auction_images   enable row level security;
alter table public.bids             enable row level security;
alter table public.bid_events       enable row level security;
alter table public.auction_results  enable row level security;
alter table public.notifications    enable row level security;
alter table public.audit_logs       enable row level security;

-- ---------------------------------------------------------------------------
-- 2. Strip Supabase's broad default grants from client roles, then grant back
--    only the minimum. Also make FUTURE tables private by default.
-- ---------------------------------------------------------------------------
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke execute on all functions in schema public from anon, authenticated, public;

alter default privileges in schema public revoke all on tables    from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke execute on functions from anon, authenticated, public;

-- ---------------------------------------------------------------------------
-- 3. CONFIDENTIAL: bids, bid_events, audit_logs
--    RLS enabled + zero policies + zero grants = unreachable from the client.
--    (Intentionally no CREATE POLICY statements for these tables.)
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- 4. profiles: a signed-in user may read only their own row. No client writes
--    (prevents self-promotion to admin).
-- ---------------------------------------------------------------------------
grant select on public.profiles to authenticated;

create policy profiles_select_own
  on public.profiles for select
  to authenticated
  using (id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- 5. auctions / auction_images: read-only catalogue for signed-in users,
--    drafts hidden. Column-level grant keeps reserve_price out of reach.
-- ---------------------------------------------------------------------------
grant select (
  id, created_by, title, description, category, item_condition,
  starting_price, currency, start_time, end_time, status, show_bid_count,
  created_at, updated_at
) on public.auctions to authenticated;

create policy auctions_select_published
  on public.auctions for select
  to authenticated
  using (status <> 'draft');

grant select on public.auction_images to authenticated;

create policy auction_images_select_published
  on public.auction_images for select
  to authenticated
  using (
    exists (
      select 1 from public.auctions a
      where a.id = auction_images.auction_id
        and a.status <> 'draft'
    )
  );

-- ---------------------------------------------------------------------------
-- 6. auction_results: readable by signed-in users (rows exist only after close).
-- ---------------------------------------------------------------------------
grant select on public.auction_results to authenticated;

create policy auction_results_select_all
  on public.auction_results for select
  to authenticated
  using (true);

-- ---------------------------------------------------------------------------
-- 7. notifications: users read their own and may only mark them read.
-- ---------------------------------------------------------------------------
grant select on public.notifications to authenticated;
grant update (read_at) on public.notifications to authenticated;

create policy notifications_select_own
  on public.notifications for select
  to authenticated
  using (user_id = (select auth.uid()));

create policy notifications_mark_read_own
  on public.notifications for update
  to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));
