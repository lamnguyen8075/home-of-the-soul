-- Nhà của Tin. Paste this in the same Supabase project as daddy-gallery:
-- Supabase → SQL → New query → Run.
-- Every table for this site starts with tin_.

create table if not exists public.tin_luot_xem (
  id uuid primary key default gen_random_uuid(),
  path text,
  ref text,
  vid text,
  seconds int not null default 0,
  ip text,
  location text,
  country text,
  city text,
  created_at timestamptz not null default now()
);

alter table public.tin_luot_xem enable row level security;

drop policy if exists "Public can insert tin_luot_xem" on public.tin_luot_xem;
create policy "Public can insert tin_luot_xem"
  on public.tin_luot_xem for insert to anon, authenticated with check (true);

drop policy if exists "Public can read tin_luot_xem" on public.tin_luot_xem;
create policy "Public can read tin_luot_xem"
  on public.tin_luot_xem for select to anon, authenticated using (true);

drop policy if exists "Public can update tin_luot_xem" on public.tin_luot_xem;
create policy "Public can update tin_luot_xem"
  on public.tin_luot_xem for update to anon, authenticated using (true) with check (true);

grant insert, select, update on public.tin_luot_xem to anon, authenticated;
