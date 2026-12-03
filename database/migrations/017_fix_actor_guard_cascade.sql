-- =============================================================================
-- 017_fix_actor_guard_cascade.sql
-- Fix for 016: deleting a draft auction cascades to its auction_images rows. At
-- that point the parent auction row is already gone, so the photo-level ownership
-- check found no owner and refused the cascade (HTTP 500 on "Delete draft").
-- The parent DELETE has already passed the same ownership check, so a photo DELETE
-- whose parent no longer exists is part of that authorised cascade and is allowed.
-- Every other rule of guard_auction_actor is unchanged.
-- =============================================================================

create or replace function public.guard_auction_actor()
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
    if v_owner is null and tg_op = 'DELETE' then
      return old;  -- cascade from an already-authorised deletion of the parent auction
    end if;
  end if;
  if v_owner is distinct from v_actor::uuid then
    raise exception 'Only the administrator who created this auction can change it' using errcode = 'insufficient_privilege';
  end if;
  return coalesce(new, old);
end;
$$;
