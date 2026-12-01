-- =============================================================================
-- 004_auction_management.sql
-- Auction lifecycle integrity, optimistic locking and image storage.
--
-- The FastAPI service layer enforces these rules first; the triggers below are
-- defence in depth so that even direct SQL cannot:
--   * jump to an invalid lifecycle state,
--   * change the commercial terms (title, prices, times) of a live auction,
--   * modify finished (closed / cancelled) auctions,
--   * delete anything but drafts.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. Optimistic locking: every successful UPDATE bumps `version`.
-- ---------------------------------------------------------------------------
alter table public.auctions
  add column version integer not null default 1 check (version >= 1),
  add column cancel_reason text check (char_length(cancel_reason) <= 500);

-- ---------------------------------------------------------------------------
-- 2. Lifecycle guard
-- ---------------------------------------------------------------------------
create function public.guard_auction_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  -- Allowed state transitions (same-state updates are edits, checked below).
  if new.status is distinct from old.status and not (
       (old.status = 'draft'     and new.status in ('scheduled', 'live', 'cancelled'))
    or (old.status = 'scheduled' and new.status in ('draft', 'live', 'cancelled'))
    or (old.status = 'live'      and new.status in ('closing', 'cancelled'))
    or (old.status = 'closing'   and new.status =  'closed')
  ) then
    raise exception 'Invalid auction status transition: % -> %', old.status, new.status
      using errcode = 'check_violation';
  end if;

  -- Finished auctions are immutable.
  if old.status in ('closed', 'cancelled') then
    raise exception 'Auction is % and can no longer be modified', old.status
      using errcode = 'check_violation';
  end if;

  -- Once bidding has started, the terms bidders agreed to are frozen.
  if old.status in ('live', 'closing') and (
       new.title          is distinct from old.title
    or new.starting_price is distinct from old.starting_price
    or new.reserve_price  is distinct from old.reserve_price
    or new.currency       is distinct from old.currency
    or new.start_time     is distinct from old.start_time
    or new.end_time       is distinct from old.end_time
    or new.created_by     is distinct from old.created_by
  ) then
    raise exception 'Title, prices and times are locked once an auction is live'
      using errcode = 'check_violation';
  end if;

  new.version := old.version + 1;
  return new;
end;
$$;

create trigger auctions_guard_update
  before update on public.auctions
  for each row execute function public.guard_auction_update();

create function public.guard_auction_delete()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if old.status <> 'draft' then
    raise exception 'Only draft auctions can be deleted (status is %)', old.status
      using errcode = 'check_violation';
  end if;
  return old;
end;
$$;

create trigger auctions_guard_delete
  before delete on public.auctions
  for each row execute function public.guard_auction_delete();

-- ---------------------------------------------------------------------------
-- 3. Image metadata (files are re-encoded by the backend before storage)
-- ---------------------------------------------------------------------------
alter table public.auction_images
  add column content_type text not null default 'image/webp'
    check (content_type in ('image/webp', 'image/jpeg', 'image/png')),
  add column width       integer check (width  between 1 and 10000),
  add column height      integer check (height between 1 and 10000),
  add column size_bytes  integer check (size_bytes between 1 and 10485760);

create unique index auction_images_storage_path_idx on public.auction_images (storage_path);

-- ---------------------------------------------------------------------------
-- 4. Storage bucket for item photos.
--    Public READ by URL (paths are random UUIDs). No storage.objects policies
--    are created, so browsers cannot upload, overwrite or delete; only the
--    backend (secret key) can write.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('auction-images', 'auction-images', true, 5242880,
        array['image/webp', 'image/jpeg', 'image/png'])
on conflict (id) do nothing;

-- Keep the new functions private (migration 003 set this as the default,
-- repeated here explicitly for clarity).
revoke execute on function public.guard_auction_update() from public, anon, authenticated;
revoke execute on function public.guard_auction_delete() from public, anon, authenticated;
