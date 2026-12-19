-- EB House Twin: update-pack inbox. Paste into SQL Editor and Run. Safe to run again.
--
-- Claude prepares an update pack (.zip of asset details + photos), encrypts it (AES-256-GCM), commits the
-- encrypted file to the repo under packs/, and adds a row here with the URL and the key. Only household members
-- can read this table, so only the app (signed in) can decrypt the pack. Settings > Update packs lists rows that
-- haven't been imported; importing sets imported_at.

create table if not exists public.update_packs (
  id          text primary key,
  title       text not null,
  url         text not null,            -- the encrypted pack (12-byte IV followed by the AES-GCM ciphertext)
  key         text not null,            -- base64url AES-256 key
  size_kb     int,
  summary     text,
  created_at  timestamptz not null default now(),
  imported_at timestamptz,
  imported_by text
);

alter table public.update_packs enable row level security;
drop policy if exists "members read packs" on public.update_packs;
create policy "members read packs" on public.update_packs for select to authenticated using (public.is_member());
drop policy if exists "members mark packs imported" on public.update_packs;
create policy "members mark packs imported" on public.update_packs for update to authenticated using (public.is_member()) with check (public.is_member());

revoke all on public.update_packs from anon;
revoke insert, delete on public.update_packs from authenticated;
grant select, update on public.update_packs to authenticated;
grant select on public.update_packs to service_role;
