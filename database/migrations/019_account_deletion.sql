-- 019: Self-service account deletion that keeps auction and sealed-bid integrity.
--
-- Accounts WITHOUT auction records are erased completely (auth user + profile cascade).
-- Accounts WITH records (bids, bid events, auctions, results) cannot be erased: those rows use
-- ON DELETE RESTRICT so every participant's verifiable result survives. Such an account becomes
-- a pseudonymous TOMBSTONE instead: the profile keeps only its UUID (already the only identifier
-- in bids, commitments and the audit chain), personal data is removed, sign-in is impossible.

alter table public.profiles add column deleted_at timestamptz;

-- Re-create the profile guard with the deletion rules added (previous rules unchanged).
create or replace function public.guard_profile_update()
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
  -- Deletion rules.
  if new.deleted_at is not null and (new.role = 'owner' or old.role = 'owner') then
    raise exception 'The Owner account cannot be deleted' using errcode = 'check_violation';
  end if;
  if old.deleted_at is not null and (
       new.deleted_at is null or new.role is distinct from old.role or not new.is_suspended) then
    raise exception 'A deleted account cannot be restored, re-activated or given another role'
      using errcode = 'check_violation';
  end if;
  if new.deleted_at is not null and not new.is_suspended then
    raise exception 'A deleted account must stay blocked' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
