-- 018: Google OAuth account-type handling.
--
-- A Google sign-in creates the auth user through Supabase (handle_new_user makes it a
-- bidder: Google metadata never carries account_type). The account type chosen on the
-- sign-in/registration screen travels as a backend-signed, short-lived intent held in an
-- HttpOnly cookie; FastAPI validates it after the code exchange and, ONLY for a brand-new
-- Google-only account, records the choice (User stays bidder, Admin becomes admin).
-- Nothing here can create an Owner.

-- Each intent may be used once (replay protection). Rows are tiny and pruned by the API.
create table public.oauth_intent_uses (
  nonce      text primary key check (char_length(nonce) between 16 and 64),
  user_id    uuid not null,
  used_at    timestamptz not null default now()
);

-- One row per account whose Google account type has been settled. Its absence on a
-- Google-only account without password or auction records means "new, not yet set up".
create table public.oauth_role_confirmations (
  user_id      uuid primary key references public.profiles (id) on delete cascade,
  account_type text not null check (account_type in ('user', 'admin', 'owner')),
  confirmed_at timestamptz not null default now()
);

-- Backend-only tables: RLS on, no policies, no grants to API roles.
alter table public.oauth_intent_uses enable row level security;
alter table public.oauth_role_confirmations enable row level security;
revoke all on public.oauth_intent_uses, public.oauth_role_confirmations from anon, authenticated;
