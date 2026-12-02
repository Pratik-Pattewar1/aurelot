-- =============================================================================
-- 007_audit_hash_chain.sql
-- Tamper-evident audit log: every row stores SHA-256 of its own content plus the
-- previous row's hash. Editing, reordering or deleting any row breaks the chain.
--
--   hash_n = SHA-256( jsonb ["sbn-audit-v1", seq, id, actor, action, entity_type,
--                            entity_id, metadata, created_at_utc, prev_hash] )
--
-- * Computed by a BEFORE INSERT trigger, so callers cannot forget or forge links.
-- * A transaction-scoped advisory lock serialises chain appends (strict order).
-- * The JSON-array encoding is unambiguous (no delimiter-injection collisions).
-- * Rows are still append-only (migration 001 trigger).
-- Limitation (documented): someone able to disable triggers AND rewrite every
-- later row could rebuild the chain; anchoring the head hash externally (e.g. in
-- published auction results) narrows this.
-- =============================================================================

alter table public.audit_logs add column chain_seq bigint;

create function public.audit_row_digest(
  p_seq bigint, p_id bigint, p_actor uuid, p_action text, p_entity_type text,
  p_entity_id text, p_metadata jsonb, p_created timestamptz, p_prev text
) returns char(64)
language sql
stable
set search_path = ''
as $$
  select encode(
    sha256(convert_to(
      jsonb_build_array(
        'sbn-audit-v1', p_seq, p_id, p_actor, p_action, p_entity_type, p_entity_id, p_metadata,
        to_char(p_created at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), p_prev
      )::text, 'UTF8')),
    'hex')
$$;

-- Backfill existing rows in insertion order (migration runs in one transaction).
alter table public.audit_logs disable trigger audit_logs_append_only;
do $$
declare
  r record;
  v_prev char(64) := null;
  v_seq bigint := 0;
begin
  for r in select * from public.audit_logs order by id loop
    v_seq := v_seq + 1;
    update public.audit_logs
       set chain_seq = v_seq,
           prev_hash = v_prev,
           hash = public.audit_row_digest(v_seq, r.id, r.actor_id, r.action, r.entity_type,
                                          r.entity_id, r.metadata, r.created_at, v_prev)
     where id = r.id
     returning hash into v_prev;
  end loop;
end;
$$;
alter table public.audit_logs enable trigger audit_logs_append_only;

alter table public.audit_logs alter column chain_seq set not null;
alter table public.audit_logs alter column hash set not null;
create unique index audit_logs_chain_seq_idx on public.audit_logs (chain_seq);

create function public.audit_chain_link()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_last record;
begin
  perform pg_advisory_xact_lock(hashtext('sbn-audit-chain'));
  select chain_seq, hash into v_last
    from public.audit_logs order by chain_seq desc limit 1;
  new.chain_seq := coalesce(v_last.chain_seq, 0) + 1;
  new.prev_hash := v_last.hash;
  new.hash := public.audit_row_digest(new.chain_seq, new.id, new.actor_id, new.action, new.entity_type,
                                      new.entity_id, new.metadata, new.created_at, new.prev_hash);
  return new;
end;
$$;

create trigger audit_logs_chain_link
  before insert on public.audit_logs
  for each row execute function public.audit_chain_link();

-- Verification: returns rows checked and the first broken sequence number (null = intact).
create function public.audit_chain_verify()
returns table (checked bigint, first_broken_seq bigint, head_hash char(64))
language sql
stable
set search_path = ''
as $$
  with ordered as (
    select a.*,
           lag(a.hash) over (order by a.chain_seq) as expected_prev,
           row_number() over (order by a.chain_seq) as expected_seq
      from public.audit_logs a
  )
  select count(*)::bigint,
         min(chain_seq) filter (
           where chain_seq <> expected_seq                                   -- deleted/inserted rows
              or prev_hash is distinct from expected_prev                    -- broken link
              or hash <> public.audit_row_digest(chain_seq, id, actor_id, action, entity_type,
                                                 entity_id, metadata, created_at, prev_hash)  -- edited row
         ),
         (select hash from public.audit_logs order by chain_seq desc limit 1)
    from ordered
$$;

revoke execute on function public.audit_row_digest(bigint, bigint, uuid, text, text, text, jsonb, timestamptz, text)
  from public, anon, authenticated;
revoke execute on function public.audit_chain_link() from public, anon, authenticated;
revoke execute on function public.audit_chain_verify() from public, anon, authenticated;
