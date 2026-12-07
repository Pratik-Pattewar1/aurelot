-- =============================================================================
-- 022_email_outbox.sql
-- Step 3, Phase A: transactional email outbox (no sending yet).
--
-- Every application email starts as an in-app notification. An AFTER INSERT trigger
-- on public.notifications writes AT MOST ONE outbox row per notification, in the SAME
-- transaction, so an email exists only if its event committed (a rolled-back bid,
-- close or publish leaves neither a notification nor an email).
--
--   email_templates_map  which notification types become which email template, its
--                        category (essential or an optional preference) and the ONLY
--                        payload keys the template may receive (allow-list)
--   email_preferences    per-user switches for the OPTIONAL categories (default on;
--                        no row = all on). Essential emails have no switch.
--   email_outbox         queue + delivery log. Never stores an email address: the
--                        worker (Phase B) resolves it at send time. Skipped emails are
--                        recorded with a reason, so every notification is accounted for.
--   email_suppressions   SHA-256 of addresses that must never be emailed (bounces,
--                        complaints, manual). No plain address is stored.
--
-- Privacy by construction:
--   * params are copied ONLY through the template's allow-list; amounts, currencies,
--     nonces, commitments, other users' ids and addresses can never be listed (check
--     constraint on the map) nor stored (check constraint on the outbox). The winner's
--     email therefore never carries the winning amount.
--   * suspended and deleted (tombstoned) accounts, suppressed addresses and accounts
--     without an address are recorded as skipped, never queued.
--
-- Failure isolation: the trigger never raises. If enqueueing fails unexpectedly, the event
-- still commits and a database WARNING names the notification id (never its payload).
--
-- Access: the outbox, the map and suppressions are backend-only (RLS on, every client
-- grant revoked). Users may read and change ONLY their own preference row.
-- Additive only: no existing table, policy, grant or publication changes, and old
-- notifications are NOT back-filled (the trigger only sees new inserts).
-- Supabase Auth emails (verification, password reset) are unaffected.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Template map
-- ---------------------------------------------------------------------------
create table public.email_templates_map (
  template          text primary key check (template ~ '^[a-z][a-z0-9_]{2,59}$'),
  notification_type text not null check (char_length(notification_type) <= 60),
  category          text not null check (category in
                      ('essential', 'bid_receipts', 'closing_reminders', 'admin_lifecycle', 'owner_alerts')),
  param_keys        text[] not null default '{}',
  enabled           boolean not null default true,
  description       text not null default '' check (char_length(description) <= 300),
  -- Confidential or identifying data can never be allow-listed into an email.
  constraint email_templates_map_no_confidential_keys check (not (param_keys && array[
    'amount', 'currency', 'clearing_price', 'reserve_price', 'revealed_amount', 'nonce', 'revealed_nonce',
    'commitment', 'ciphertext', 'winner_id', 'winner_bid_id', 'bidder_id', 'user_id', 'email', 'full_name',
    'reason', 'message']::text[]))
);

insert into public.email_templates_map (template, notification_type, category, param_keys, description) values
  -- The bidder's own bid actions (optional receipts)
  ('bid_submitted',          'bid.submitted',          'bid_receipts',      '{auction_id,title,revision}', 'Sealed bid submitted'),
  ('bid_resubmitted',        'bid.submitted',          'bid_receipts',      '{auction_id,title,revision}', 'Sealed bid re-submitted after a withdrawal'),
  ('bid_revised',            'bid.revised',            'bid_receipts',      '{auction_id,title,revision}', 'Sealed bid revised'),
  ('bid_withdrawn',          'bid.withdrawn',          'bid_receipts',      '{auction_id,title,revision}', 'Bid withdrawn'),
  -- Results and cancellation for participants (essential). result_won has NO amount.
  ('result_won',             'auction.won',            'essential',         '{auction_id,title}',          'You won: view your result in the app'),
  ('result_closed',          'auction.ended',          'essential',         '{auction_id,title,outcome}',  'Auction closed; your bid was not the winning bid'),
  ('result_reserve_not_met', 'auction.ended',          'essential',         '{auction_id,title}',          'Auction closed without a sale (reserve not met)'),
  ('result_not_considered',  'auction.ended',          'essential',         '{auction_id,title}',          'Your bid was not valid at closing'),
  ('result_withdrawn',       'auction.ended_withdrawn','essential',         '{auction_id,title}',          'Auction closed; your withdrawn bid was not considered'),
  ('auction_cancelled',      'auction.cancelled',      'essential',         '{auction_id,title}',          'Auction cancelled; your sealed bid was never opened'),
  -- Reminders (optional)
  ('closing_reminder',       'auction.closing_soon',   'closing_reminders', '{auction_id,title,end_time,bid_active}', 'Auction closes within 24 hours'),
  -- The auction's Admin (optional)
  ('admin_live',             'admin.auction_live',     'admin_lifecycle',   '{auction_id,title,end_time}', 'Your auction is live'),
  ('admin_closing',          'admin.auction_closing',  'admin_lifecycle',   '{auction_id,title,end_time}', 'Your auction closed for bidding'),
  ('admin_results',          'admin.results_available','admin_lifecycle',   '{auction_id,title,outcome,total_bids}', 'Results are ready'),
  -- The Owner: reaching an AI limit is essential; the early warning and milestones are optional
  ('owner_quota_limit',      'ai.quota_threshold',     'essential',         '{provider,threshold,used,limit}', 'AI provider daily limit reached'),
  ('owner_quota_warning',    'ai.quota_threshold',     'owner_alerts',      '{provider,threshold,used,limit}', 'AI provider nearing its daily limit'),
  ('owner_milestone',        'owner.milestone',        'owner_alerts',      '{metric,threshold}',          'Platform milestone reached');
-- Deliberately NOT mapped: auction.published (new-auction broadcast stays in-app only).

-- ---------------------------------------------------------------------------
-- Preferences (optional categories only)
-- ---------------------------------------------------------------------------
create table public.email_preferences (
  user_id           uuid primary key references public.profiles (id) on delete cascade,
  bid_receipts      boolean not null default true,
  closing_reminders boolean not null default true,
  admin_lifecycle   boolean not null default true,
  owner_alerts      boolean not null default true,
  updated_at        timestamptz not null default now()
);

create trigger email_preferences_set_updated_at
  before update on public.email_preferences
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Suppressions (hashed addresses only)
-- ---------------------------------------------------------------------------
create table public.email_suppressions (
  email_sha256 char(64) primary key check (email_sha256 ~ '^[0-9a-f]{64}$'),
  reason       text not null check (reason in ('hard_bounce', 'complaint', 'unsubscribe_all', 'manual')),
  created_at   timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Outbox
-- ---------------------------------------------------------------------------
create table public.email_outbox (
  id                  uuid primary key default gen_random_uuid(),
  notification_id     uuid not null references public.notifications (id) on delete cascade,
  user_id             uuid not null references public.profiles (id) on delete cascade,
  template            text not null references public.email_templates_map (template),
  category            text not null,
  params              jsonb not null default '{}'::jsonb check (jsonb_typeof(params) = 'object'),
  status              text not null default 'queued' check (status in
                        ('queued', 'sending', 'sent', 'failed_retrying', 'dead', 'skipped', 'cancelled')),
  skip_reason         text check (skip_reason in ('preference', 'suspended', 'deleted', 'suppressed', 'no_address')),
  attempts            integer not null default 0 check (attempts >= 0),
  next_attempt_at     timestamptz not null default now(),
  locked_until        timestamptz,
  provider            text check (char_length(provider) <= 40),
  provider_message_id text check (char_length(provider_message_id) <= 200),
  last_error          text check (char_length(last_error) <= 200),
  created_at          timestamptz not null default now(),
  sent_at             timestamptz,
  -- One email per source notification: the core duplicate guard.
  constraint email_outbox_one_per_notification unique (notification_id),
  constraint email_outbox_skip_reason_matches check ((status = 'skipped') = (skip_reason is not null)),
  -- Defence in depth: even a hand-written insert cannot store confidential data.
  constraint email_outbox_no_confidential_params check (not (params ?| array[
    'amount', 'currency', 'clearing_price', 'reserve_price', 'revealed_amount', 'nonce', 'revealed_nonce',
    'commitment', 'ciphertext', 'winner_id', 'winner_bid_id', 'bidder_id', 'user_id', 'email', 'full_name',
    'reason', 'message']))
);

create index email_outbox_due_idx on public.email_outbox (next_attempt_at)
  where status in ('queued', 'failed_retrying');
create index email_outbox_user_idx on public.email_outbox (user_id, created_at desc);

-- ---------------------------------------------------------------------------
-- Which template a notification becomes (null = no email)
-- ---------------------------------------------------------------------------
create or replace function public.email_template_for(p_type text, p_payload jsonb)
returns text
language sql
immutable
set search_path = ''
as $$
  select case p_type
    when 'bid.submitted' then
      case when p_payload->'resubmitted' = 'true'::jsonb then 'bid_resubmitted' else 'bid_submitted' end
    when 'bid.revised'   then 'bid_revised'
    when 'bid.withdrawn' then 'bid_withdrawn'
    when 'auction.won'   then 'result_won'
    when 'auction.ended' then
      case
        when p_payload->'your_bid_valid' = 'false'::jsonb then 'result_not_considered'
        when p_payload->>'outcome' = 'reserve_not_met'          then 'result_reserve_not_met'
        else 'result_closed'
      end
    when 'auction.ended_withdrawn' then 'result_withdrawn'
    when 'auction.cancelled'       then 'auction_cancelled'
    when 'auction.closing_soon'    then 'closing_reminder'
    when 'admin.auction_live'      then 'admin_live'
    when 'admin.auction_closing'   then 'admin_closing'
    when 'admin.results_available' then 'admin_results'
    when 'ai.quota_threshold' then
      -- Compared as jsonb numbers, so a malformed value can never raise an error.
      case when jsonb_typeof(p_payload->'threshold') = 'number' and p_payload->'threshold' >= '100'::jsonb
           then 'owner_quota_limit' else 'owner_quota_warning' end
    when 'owner.milestone' then 'owner_milestone'
    else null
  end
$$;

-- ---------------------------------------------------------------------------
-- The transactional enqueue trigger
-- ---------------------------------------------------------------------------
create or replace function public.notifications_enqueue_email()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_template  text;
  v_map       public.email_templates_map%rowtype;
  v_deleted   timestamptz;
  v_suspended boolean;
  v_email     text;
  v_allowed   boolean;
  v_reason    text;
  v_params    jsonb;
begin
  v_template := public.email_template_for(new.type, new.payload);
  if v_template is null then
    return null;                                  -- not an emailed notification type
  end if;
  select * into v_map from public.email_templates_map m
   where m.template = v_template and m.notification_type = new.type and m.enabled;
  if not found then
    return null;                                  -- template switched off (or type mismatch)
  end if;

  select p.deleted_at, p.is_suspended into v_deleted, v_suspended
  from public.profiles p where p.id = new.user_id;
  select u.email into v_email from auth.users u where u.id = new.user_id;

  -- Optional categories follow the user's switch (no row = default on); essential always allowed.
  select case v_map.category
           when 'bid_receipts'      then ep.bid_receipts
           when 'closing_reminders' then ep.closing_reminders
           when 'admin_lifecycle'   then ep.admin_lifecycle
           when 'owner_alerts'      then ep.owner_alerts
         end
    into v_allowed
  from public.email_preferences ep where ep.user_id = new.user_id;

  v_reason := case
    when v_deleted is not null then 'deleted'
    when coalesce(v_suspended, false) then 'suspended'
    when v_email is null or btrim(v_email) = '' then 'no_address'
    when exists (select 1 from public.email_suppressions s
                 where s.email_sha256 = encode(sha256(convert_to(lower(btrim(v_email)), 'UTF8')), 'hex'))
      then 'suppressed'
    when v_map.category <> 'essential' and v_allowed is false then 'preference'
    else null
  end;

  -- Only allow-listed keys are copied: nothing else in the payload can reach an email.
  select coalesce(jsonb_object_agg(kv.key, kv.value), '{}'::jsonb) into v_params
  from jsonb_each(new.payload) kv
  where kv.key = any (v_map.param_keys);

  insert into public.email_outbox (notification_id, user_id, template, category, params, status, skip_reason)
  values (new.id, new.user_id, v_map.template, v_map.category, v_params,
          case when v_reason is null then 'queued' else 'skipped' end, v_reason)
  on conflict (notification_id) do nothing;
  return null;
exception when others then
  -- An email problem must never roll back the business event (bid, close, publish...).
  -- Only the email is skipped; the warning names the notification, never its payload.
  raise warning 'email enqueue skipped for notification % (%)', new.id, sqlstate;
  return null;
end;
$$;

revoke all on function public.notifications_enqueue_email() from public, anon, authenticated;
revoke all on function public.email_template_for(text, jsonb) from public, anon, authenticated;

create trigger notifications_enqueue_email
  after insert on public.notifications
  for each row execute function public.notifications_enqueue_email();

-- ---------------------------------------------------------------------------
-- Access control
-- ---------------------------------------------------------------------------
alter table public.email_templates_map enable row level security;
alter table public.email_outbox        enable row level security;
alter table public.email_suppressions  enable row level security;
alter table public.email_preferences   enable row level security;

revoke all on public.email_templates_map from anon, authenticated;
revoke all on public.email_outbox        from anon, authenticated;
revoke all on public.email_suppressions  from anon, authenticated;
revoke all on public.email_preferences   from anon, authenticated;

-- Users: read, create and change ONLY their own preference row (only the switch columns).
grant select on public.email_preferences to authenticated;
grant insert (user_id, bid_receipts, closing_reminders, admin_lifecycle, owner_alerts)
  on public.email_preferences to authenticated;
grant update (bid_receipts, closing_reminders, admin_lifecycle, owner_alerts)
  on public.email_preferences to authenticated;

create policy email_preferences_select_own on public.email_preferences
  for select to authenticated using (user_id = (select auth.uid()));
create policy email_preferences_insert_own on public.email_preferences
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy email_preferences_update_own on public.email_preferences
  for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

comment on table public.email_outbox is
  'Transactional email queue + delivery log (backend only). One row per source notification; never stores an address.';
comment on table public.email_preferences is
  'Optional email categories per user (default on). Essential emails have no switch.';
