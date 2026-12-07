-- =============================================================================
-- 020_bid_withdrawal.sql
-- Sealed-bid withdrawal and re-submission, enforced in the database.
--
-- Design (keeps the existing architecture):
--   * still ONE bid row per bidder per auction; the row is never deleted
--   * withdrawal marks the CURRENT revision as withdrawn (withdrawn_at,
--     withdrawn_revision); ciphertext, commitment and revision are untouched
--   * a later bid is a normal revision (revision + 1, fresh nonce, fresh
--     commitment) that clears the withdrawal in the same write, so it counts
--     toward the existing 50-revision limit
--   * bid_events (append-only) gains 'withdrawn' and 'resubmitted' events;
--     earlier events are never changed
--   * withdrawn bids are never decrypted or revealed, never counted as
--     eligible and never part of the result's commitments_root
--
-- Every bid change (revision, withdrawal, re-submission) still requires the
-- auction to be LIVE and the DATABASE clock to be before end_time, and now
-- also requires an active (non-suspended) bidder account.
--
-- No existing row is modified: both new columns are NULL for existing bids,
-- which means "active", exactly the behaviour before this migration.
-- RLS is unchanged: bids/bid_events still have no client grants or policies.
-- =============================================================================

alter table public.bids
  add column withdrawn_at       timestamptz,
  add column withdrawn_revision integer,
  add constraint bids_withdrawal_consistent check (
    (withdrawn_at is null and withdrawn_revision is null)
    or (withdrawn_at is not null and withdrawn_revision is not null and withdrawn_revision = revision)
  );

comment on column public.bids.withdrawn_at is
  'Set when the bidder withdrew the current revision; cleared only by a new sealed revision.';
comment on column public.bids.withdrawn_revision is
  'The revision that was withdrawn (always equal to revision while withdrawn).';

-- bid_events: allow the two new event types. The original inline check is
-- located by definition (its generated name is not relied on).
do $$
declare
  c text;
begin
  for c in
    select conname from pg_constraint
    where conrelid = 'public.bid_events'::regclass and contype = 'c'
      and pg_get_constraintdef(oid) like '%''submitted''%'
  loop
    execute format('alter table public.bid_events drop constraint %I', c);
  end loop;
end;
$$;

alter table public.bid_events
  add constraint bid_events_event_check
  check (event in ('submitted', 'revised', 'withdrawn', 'resubmitted'));

-- ---------------------------------------------------------------------------
-- Bid write guard (replaces the 006 version; all 006 rules are kept).
-- ---------------------------------------------------------------------------
create or replace function public.guard_bid_write()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_status    public.auction_status;
  v_end       timestamptz;
  v_role      public.app_role;
  v_suspended boolean;
  sealed_changed     boolean;
  reveal_changed     boolean;
  withdrawal_changed boolean;
begin
  if tg_op = 'DELETE' then
    raise exception 'Bids cannot be deleted' using errcode = 'check_violation';
  end if;

  select status, end_time into v_status, v_end
  from public.auctions where id = new.auction_id;

  if tg_op = 'INSERT' then
    if v_status is distinct from 'live' or clock_timestamp() >= v_end then
      raise exception 'Bidding is closed for this auction' using errcode = 'check_violation';
    end if;
    if new.revision <> 1 or new.revealed_amount is not null or new.commitment_verified is not null
       or new.revealed_nonce is not null or new.invalid_reason is not null then
      raise exception 'A new bid must be revision 1 and unrevealed' using errcode = 'check_violation';
    end if;
    if new.withdrawn_at is not null or new.withdrawn_revision is not null then
      raise exception 'A new bid cannot start withdrawn' using errcode = 'check_violation';
    end if;
    return new;
  end if;

  -- UPDATE
  if new.id <> old.id or new.auction_id <> old.auction_id or new.bidder_id <> old.bidder_id
     or new.first_submitted_at <> old.first_submitted_at then
    raise exception 'Bid identity columns are immutable' using errcode = 'check_violation';
  end if;

  sealed_changed := (new.ciphertext, new.iv, new.key_version, new.commitment, new.revision, new.submitted_at)
                    is distinct from
                    (old.ciphertext, old.iv, old.key_version, old.commitment, old.revision, old.submitted_at);
  reveal_changed := (new.revealed_amount, new.commitment_verified, new.revealed_nonce, new.invalid_reason)
                    is distinct from
                    (old.revealed_amount, old.commitment_verified, old.revealed_nonce, old.invalid_reason);
  withdrawal_changed := (new.withdrawn_at, new.withdrawn_revision)
                        is distinct from
                        (old.withdrawn_at, old.withdrawn_revision);

  if sealed_changed and reveal_changed then
    raise exception 'A bid cannot be revised and revealed in one write' using errcode = 'check_violation';
  end if;
  if withdrawal_changed and reveal_changed then
    raise exception 'A bid cannot be withdrawn and revealed in one write' using errcode = 'check_violation';
  end if;

  if sealed_changed or withdrawal_changed then
    if v_status is distinct from 'live' or clock_timestamp() >= v_end then
      raise exception 'Bidding is closed for this auction' using errcode = 'check_violation';
    end if;
    select role, is_suspended into v_role, v_suspended from public.profiles where id = new.bidder_id;
    if v_role is distinct from 'bidder' or v_suspended is distinct from false then
      raise exception 'Only active bidder accounts can change a bid' using errcode = 'check_violation';
    end if;
  end if;

  if sealed_changed then
    if new.revision <> old.revision + 1 then
      raise exception 'Bid revisions must increase by exactly one' using errcode = 'check_violation';
    end if;
    if new.revealed_amount is not null or new.commitment_verified is not null then
      raise exception 'A live bid cannot carry reveal data' using errcode = 'check_violation';
    end if;
    if new.withdrawn_at is not null or new.withdrawn_revision is not null then
      raise exception 'A new sealed revision is always active' using errcode = 'check_violation';
    end if;
  elsif withdrawal_changed then
    -- Without a new sealed revision the only legal change is active -> withdrawn.
    if old.withdrawn_at is not null or new.withdrawn_at is null then
      raise exception 'A withdrawal can only be cleared by a new sealed bid' using errcode = 'check_violation';
    end if;
    if new.withdrawn_revision <> old.revision then
      raise exception 'Only the current revision can be withdrawn' using errcode = 'check_violation';
    end if;
    if new.withdrawn_at > clock_timestamp() then
      raise exception 'Withdrawal time cannot be in the future' using errcode = 'check_violation';
    end if;
  end if;

  if reveal_changed then
    if v_status is distinct from 'closing' then
      raise exception 'Bids can only be revealed while the auction is closing' using errcode = 'check_violation';
    end if;
    if old.commitment_verified is not null then
      raise exception 'A bid can only be revealed once' using errcode = 'check_violation';
    end if;
    if old.withdrawn_at is not null then
      raise exception 'A withdrawn bid is never revealed' using errcode = 'check_violation';
    end if;
  end if;

  return new;
end;
$$;

revoke execute on function public.guard_bid_write() from public, anon, authenticated;

-- My Bids lists a bidder's participation newest first; history is read per bid.
create index if not exists bids_bidder_submitted_idx on public.bids (bidder_id, submitted_at desc);
create index if not exists bid_events_bid_idx on public.bid_events (bid_id, id);
