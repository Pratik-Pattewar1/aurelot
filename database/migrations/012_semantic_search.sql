-- =============================================================================
-- 012_semantic_search.sql
-- pgvector embeddings of PUBLIC listing text (title, category, condition,
-- description) for natural-language search. Computed locally by the backend
-- (all-MiniLM-L6-v2, 384 dims). Never contains prices, reserves or bid data.
-- The new columns are not granted to client roles (column-level grants in 003).
-- =============================================================================

create extension if not exists vector with schema extensions;

alter table public.auctions
  add column embedding       extensions.vector(384),
  add column embedding_model text,
  add column embedding_hash  char(64);   -- SHA-256 of the embedded text: detects edits

create index auctions_embedding_hnsw_idx
  on public.auctions using hnsw (embedding extensions.vector_cosine_ops);

-- Keyword fallback (used when the embedding model is unavailable).
create index auctions_fts_idx on public.auctions using gin (
  to_tsvector('english', coalesce(title, '') || ' ' || coalesce(category, '') || ' ' ||
                         coalesce(item_condition, '') || ' ' || coalesce(description, ''))
);
