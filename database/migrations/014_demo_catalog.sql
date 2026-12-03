-- =============================================================================
-- 014_demo_catalog.sql
-- Marks demonstration catalogue listings (seeded by backend/scripts/seed_catalog.py)
-- so they are always distinguishable from genuine admin-created auctions and the
-- seed is idempotent (one row per catalog_key).
--
-- Additive only: NULL for every existing auction. No grant is added, so the
-- column is NOT readable by browser clients (auctions uses a column-list grant);
-- the backend exposes it to administrators only.
-- =============================================================================

alter table public.auctions
  add column catalog_key text
    constraint auctions_catalog_key_format check (catalog_key ~ '^demo-[a-z0-9-]{3,80}$');

create unique index auctions_catalog_key_uidx on public.auctions (catalog_key) where catalog_key is not null;

comment on column public.auctions.catalog_key is
  'Non-null only for demonstration catalogue listings (seed_catalog.py). Never set by the application.';
