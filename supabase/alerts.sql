-- EB House Twin: daily digest (email + push) at 8 AM Eastern. Safe to run again.

-- Devices that receive notifications (each person manages their own)
create table if not exists public.push_subs (
  endpoint   text primary key,
  sub        jsonb not null,
  email      text not null default (auth.jwt() ->> 'email'),
  device     text,
  created_at timestamptz not null default now()
);
alter table public.push_subs enable row level security;
drop policy if exists "own devices read" on public.push_subs;
drop policy if exists "own devices add" on public.push_subs;
drop policy if exists "own devices change" on public.push_subs;
drop policy if exists "own devices remove" on public.push_subs;
create policy "own devices read"   on public.push_subs for select to authenticated using (lower(email) = lower(auth.jwt() ->> 'email'));
create policy "own devices add"    on public.push_subs for insert to authenticated with check (public.is_member() and lower(email) = lower(auth.jwt() ->> 'email'));
create policy "own devices change" on public.push_subs for update to authenticated using (lower(email) = lower(auth.jwt() ->> 'email')) with check (lower(email) = lower(auth.jwt() ->> 'email'));
create policy "own devices remove" on public.push_subs for delete to authenticated using (lower(email) = lower(auth.jwt() ->> 'email'));
revoke all on public.push_subs from anon;
grant select, insert, update, delete on public.push_subs to authenticated;

-- Server-only tables: no policies, so only the server function can read them
create table if not exists public.app_secrets (name text primary key, value text not null);
alter table public.app_secrets enable row level security;
revoke all on public.app_secrets from anon, authenticated;
insert into public.app_secrets (name, value)
values ('cron', replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', ''))
on conflict (name) do nothing;

create table if not exists public.digest_log (day date primary key, sent_at timestamptz not null default now(), summary jsonb);
alter table public.digest_log enable row level security;
revoke all on public.digest_log from anon, authenticated;

-- The digest function runs as the server role
grant select, insert, update, delete on public.app_secrets, public.digest_log, public.push_subs to service_role;
grant select on public.records, public.members to service_role;

-- Hourly call; the function only sends during the 8 AM Eastern hour, once a day (handles daylight saving)
create extension if not exists pg_cron;
create extension if not exists pg_net;
select cron.unschedule(jobid) from cron.job where jobname = 'ebtwin-digest';
select cron.schedule('ebtwin-digest', '0 * * * *', $job$
  select net.http_post(
    url := 'https://eyiltflydxskkclwdzix.supabase.co/functions/v1/daily-digest',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-cron-secret', (select value from public.app_secrets where name = 'cron')),
    body := '{}'::jsonb,
    timeout_milliseconds := 30000);
$job$);

select jobname, schedule, active from cron.job where jobname = 'ebtwin-digest';
