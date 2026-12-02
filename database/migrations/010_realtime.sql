-- =============================================================================
-- 010_realtime.sql
-- Supabase Realtime, deliberately minimal:
--   * notifications  : each user receives ONLY their own rows (existing RLS policy
--                      notifications_select_own is enforced by Realtime per subscriber)
--   * auction_events : public status changes of published auctions, with SAFE
--                      columns only (no prices, no reserve, no bid data)
-- The auctions table itself is NOT published (its rows contain reserve_price),
-- and bids / bid_events are never published.
-- =============================================================================

create table public.auction_events (
  id          bigint generated always as identity primary key,
  auction_id  uuid not null references public.auctions (id) on delete cascade,
  status      public.auction_status not null,
  title       text not null,
  created_at  timestamptz not null default now()
);

create index auction_events_auction_idx on public.auction_events (auction_id, id desc);

alter table public.auction_events enable row level security;
revoke all on public.auction_events from anon, authenticated;
grant select on public.auction_events to authenticated;

create policy auction_events_select_signed_in
  on public.auction_events for select
  to authenticated
  using (true);  -- rows only ever describe published auctions (see trigger)

create function public.emit_auction_event()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  -- Only public transitions: never draft rows, never a draft being cancelled.
  if new.status is distinct from old.status
     and new.status <> 'draft'
     and not (old.status = 'draft' and new.status = 'cancelled') then
    insert into public.auction_events (auction_id, status, title)
    values (new.id, new.status, new.title);
  end if;
  return new;
end;
$$;

create trigger auctions_emit_event
  after update of status on public.auctions
  for each row execute function public.emit_auction_event();

revoke execute on function public.emit_auction_event() from public, anon, authenticated;

alter publication supabase_realtime add table public.notifications, public.auction_events;
