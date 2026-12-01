-- =============================================================================
-- 002_auth_profiles.sql
-- Automatically provision a profile row when a user signs up via Supabase Auth.
--
-- Security notes
--   * The role is ALWAYS 'bidder' on signup. It is never read from user
--     metadata (which the user controls). Admins are promoted server-side only
--     (see backend/scripts/promote_admin.py).
--   * SECURITY DEFINER with an empty search_path prevents search-path hijacking.
-- =============================================================================

create function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, full_name)
  values (
    new.id,
    left(btrim(coalesce(new.raw_user_meta_data ->> 'full_name', '')), 120)
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Backfill profiles for any users that existed before this migration.
insert into public.profiles (id, full_name)
select u.id, left(btrim(coalesce(u.raw_user_meta_data ->> 'full_name', '')), 120)
from auth.users u
on conflict (id) do nothing;
