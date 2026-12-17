-- EB House Twin: view-only share links. Paste into SQL Editor and Run. Safe to run again.
--
-- A share link is https://trombonepunk81.github.io/EB_House-digital-twin/#view=<token>.
-- Whoever has it can see tasks, asset details, references and photos, but can't change anything.
-- The page never reads the database directly: the daily-digest Edge Function checks the token
-- (?action=share and ?action=sharefile) and returns the data with the server key.
-- Members make and turn off links in Settings > Share a view-only link.

create table if not exists public.share_links (
  token      text primary key,
  label      text,
  created_by text default (auth.jwt() ->> 'email'),
  created_at timestamptz not null default now(),
  last_used  timestamptz,
  revoked    boolean not null default false
);

alter table public.share_links enable row level security;
drop policy if exists "members manage share links" on public.share_links;
create policy "members manage share links" on public.share_links for all to authenticated
  using (public.is_member()) with check (public.is_member());

revoke all on public.share_links from anon;
grant select, insert, update, delete on public.share_links to authenticated;
grant select, update on public.share_links to service_role;
grant select on public.records to service_role;
