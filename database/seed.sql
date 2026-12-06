-- =============================================================================
-- seed.sql: development sample data (NOT a migration; safe to re-run).
--
-- Prerequisite: at least one admin exists. Create one by signing up in the app
-- and running:  python scripts/promote_admin.py you@example.com
--
-- Prices are in minor units (paise): 250000 = ₹2,500.00
-- Re-running is safe: rows are keyed by title and skipped if already present.
-- =============================================================================
do $$
declare
  v_admin uuid;
begin
  select id into v_admin
  from public.profiles
  where role = 'admin'
  order by created_at
  limit 1;

  if v_admin is null then
    raise exception 'No admin profile found. Promote a user to admin before seeding.';
  end if;

  insert into public.auctions
    (created_by, title, description, category, item_condition,
     starting_price, reserve_price, start_time, end_time, status)
  select v_admin, s.title, s.description, s.category, s.item_condition,
         s.starting_price, s.reserve_price, s.start_time, s.end_time,
         s.status::public.auction_status
  from (values
    ('Vintage Leica M3 Rangefinder Camera',
     'A 1956 Leica M3 body in working condition with original leather case. Shutter speeds tested and accurate.',
     'Cameras', 'Used - Excellent', 2500000::bigint, 3500000::bigint,
     now() - interval '1 day', now() + interval '2 days', 'live'),
    ('Hand-woven Kanchipuram Silk Saree',
     'Pure mulberry silk with real zari border, woven by a master weaver family. Charity lot: proceeds support the weavers'' cooperative.',
     'Textiles', 'New', 1800000, null,
     now() - interval '6 hours', now() + interval '20 hours', 'live'),
    ('Signed First Edition: The God of Small Things',
     'First Indian edition (1997), signed by the author on the title page. Light shelf wear on dust jacket.',
     'Books', 'Used - Good', 1200000, 1500000,
     now() - interval '2 days', now() + interval '3 hours', 'live'),
    ('Mid-century Teak Writing Desk',
     'Solid teak desk with three drawers, restored finish. Dimensions 120 x 60 x 75 cm. Local pickup only.',
     'Furniture', 'Restored', 900000, null,
     now() + interval '1 day', now() + interval '4 days', 'scheduled'),
    -- Kept unpublished (draft): no openly licensed photo of this specific artwork exists (docs/ASSET_SOURCES.md).
    ('Original Watercolour: Monsoon over Kerala Backwaters',
     'Original watercolour on 300gsm cold-press paper, 40 x 30 cm, framed. Certificate of authenticity included.',
     'Art', 'New', 3000000, 4500000,
     now() + interval '2 days', now() + interval '6 days', 'draft'),
    ('Mechanical Keyboard: Custom Build (Draft)',
     'Draft listing: still being photographed. Should NOT be visible to bidders.',
     'Electronics', 'Used - Excellent', 600000, null,
     now() + interval '3 days', now() + interval '5 days', 'draft')
  ) as s(title, description, category, item_condition, starting_price,
         reserve_price, start_time, end_time, status)
  where not exists (select 1 from public.auctions a where a.title = s.title);
end;
$$;
