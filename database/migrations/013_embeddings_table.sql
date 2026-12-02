-- =============================================================================
-- 013_embeddings_table.sql
-- Design fix for 012: refreshing embeddings ON the auctions row would fire the
-- lifecycle trigger, bump `version` and cause spurious edit conflicts for admins.
-- Embeddings are derived data, so they live in their own table.
-- Backend-only: RLS enabled, no client grants.
-- =============================================================================

drop index if exists public.auctions_embedding_hnsw_idx;
alter table public.auctions
  drop column if exists embedding,
  drop column if exists embedding_model,
  drop column if exists embedding_hash;

create table public.auction_embeddings (
  auction_id   uuid primary key references public.auctions (id) on delete cascade,
  embedding    extensions.vector(384) not null,
  model        text not null,
  text_hash    char(64) not null,            -- SHA-256 of the embedded public text
  embedded_at  timestamptz not null default now()
);

create index auction_embeddings_hnsw_idx
  on public.auction_embeddings using hnsw (embedding extensions.vector_cosine_ops);

alter table public.auction_embeddings enable row level security;
revoke all on public.auction_embeddings from anon, authenticated;
