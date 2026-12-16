-- EB House Twin: database setup for Supabase.
-- Paste into SQL Editor and Run. Safe to run again.
--
-- One table, "records", holds everything the app saves (tasks with their comments,
-- asset details, references, task types, categories, people), one row per item.
-- Photos and files go in the private "files" storage bucket.
-- Only email addresses listed in "members" can read or write anything.

-- Who is allowed in
create table if not exists public.members (
  email text primary key,
  name  text,
  added_at timestamptz not null default now()
);
insert into public.members (email, name) values ('emoryburch07@gmail.com', null)
  on conflict (email) do nothing;

create or replace function public.is_member() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.members m where lower(m.email) = lower(auth.jwt() ->> 'email'));
$$;
revoke all on function public.is_member() from public;
grant execute on function public.is_member() to authenticated;

-- App data, one row per item
create table if not exists public.records (
  kind       text not null,            -- task | asset | ref | config
  id         text not null,
  data       jsonb,
  deleted    boolean not null default false,
  updated_at timestamptz not null default clock_timestamp(),
  updated_by text,
  primary key (kind, id)
);
create index if not exists records_updated_at on public.records (updated_at);

-- The server stamps every change, so device clocks don't matter
create or replace function public.records_stamp() returns trigger
language plpgsql as $$
begin
  new.updated_at := clock_timestamp();
  new.updated_by := auth.jwt() ->> 'email';
  return new;
end $$;
drop trigger if exists records_stamp on public.records;
create trigger records_stamp before insert or update on public.records
  for each row execute function public.records_stamp();

alter table public.members enable row level security;
alter table public.records enable row level security;

drop policy if exists "members read members" on public.members;
create policy "members read members" on public.members for select to authenticated using (public.is_member());

drop policy if exists "members read" on public.records;
drop policy if exists "members add" on public.records;
drop policy if exists "members change" on public.records;
create policy "members read"   on public.records for select to authenticated using (public.is_member());
create policy "members add"    on public.records for insert to authenticated with check (public.is_member());
create policy "members change" on public.records for update to authenticated using (public.is_member()) with check (public.is_member());
-- No delete policy: the app marks items deleted so other devices learn about it.

revoke all on public.records, public.members from anon;
grant select, insert, update on public.records to authenticated;
grant select on public.members to authenticated;

-- Private bucket for photos and files (25 MB per file)
insert into storage.buckets (id, name, public, file_size_limit)
values ('files', 'files', false, 26214400)
on conflict (id) do update set public = false, file_size_limit = 26214400;

drop policy if exists "members read files" on storage.objects;
drop policy if exists "members add files" on storage.objects;
drop policy if exists "members change files" on storage.objects;
drop policy if exists "members remove files" on storage.objects;
create policy "members read files"   on storage.objects for select to authenticated using (bucket_id = 'files' and public.is_member());
create policy "members add files"    on storage.objects for insert to authenticated with check (bucket_id = 'files' and public.is_member());
create policy "members change files" on storage.objects for update to authenticated using (bucket_id = 'files' and public.is_member());
create policy "members remove files" on storage.objects for delete to authenticated using (bucket_id = 'files' and public.is_member());

-- To let someone else in later:
--   insert into public.members (email, name) values ('someone@example.com', 'Name');
-- and invite them under Authentication > Users.
