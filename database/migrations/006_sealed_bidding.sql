-- =============================================================================
-- 006_sealed_bidding.sql
-- Database-level guarantees for sealed bids (defence in depth behind FastAPI):
--   * a bid can only be written while its auction is LIVE and before end_time
--     (database clock, clock_timestamp(): not the transaction start time)
--   * each revision increments by exactly one; identity columns are immutable
--   * reveal columns can only be set once, while the auction is CLOSING
--   * bids can never be deleted or truncated; results are write-once
-- RLS is unchanged: bids/bid_events have no client grants and no policies.
-- =============================================================================

alter table public.bids
  add column first_submitted_at timestamptz not null default now(),
  add column revealed_nonce     char(64) check (revealed_nonce ~ '^[0-9a-f]{64}$'),
  add column invalid_reason     text check (char_length(invalid_reason) <= 200),
  add constraint bids_revision_limit check (revision <= 50);

alter table public.auction_results
  add column outcome text not null default 'no_bids'
    check (outcome in ('winner', 'reserve_not_met', 'no_valid_bids', 'no_bids')),
  add column valid_bids integer not null default 0 check (valid_bids >= 0);

-- ---------------------------------------------------------------------------
-- Bid write guard
-- ---------------------------------------------------------------------------
create function public.guard_bid_write()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_status public.auction_status;
  v_end    timestamptz;
  sealed_changed boolean;
  reveal_changed boolean;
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

  if sealed_changed and reveal_changed then
    raise exception 'A bid cannot be revised and revealed in one write' using errcode = 'check_violation';
  end if;

  if sealed_changed then
    if v_status is distinct from 'live' or clock_timestamp() >= v_end then
      raise exception 'Bidding is closed for this auction' using errcode = 'check_violation';
    end if;
    if new.revision <> old.revision + 1 then
      raise exception 'Bid revisions must increase by exactly one' using errcode = 'check_violation';
    end if;
    if new.revealed_amount is not null or new.commitment_verified is not null then
      raise exception 'A live bid cannot carry reveal data' using errcode = 'check_violation';
    end if;
  end if;

  if reveal_changed then
    if v_status is distinct from 'closing' then
      raise exception 'Bids can only be revealed while the auction is closing' using errcode = 'check_violation';
    end if;
    if old.commitment_verified is not null then
      raise exception 'A bid can only be revealed once' using errcode = 'check_violation';
    end if;
  end if;

  return new;
end;
$$;

create trigger bids_guard_write
  before insert or update or delete on public.bids
  for each row execute function public.guard_bid_write();

create trigger bids_no_truncate
  before truncate on public.bids
  for each statement execute function public.prevent_mutation();

-- ---------------------------------------------------------------------------
-- Results are write-once evidence.
-- ---------------------------------------------------------------------------
create trigger auction_results_append_only
  before update or delete on public.auction_results
  for each row execute function public.prevent_mutation();
create trigger auction_results_no_truncate
  before truncate on public.auction_results
  for each statement execute function public.prevent_mutation();

create index bids_auction_bidder_idx on public.bids (auction_id, bidder_id);

revoke execute on function public.guard_bid_write() from public, anon, authenticated;
