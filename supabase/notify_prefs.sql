-- EB House Twin: each person's notification settings. Safe to run again.
create table if not exists public.notify_prefs (
  email      text primary key default (auth.jwt() ->> 'email'),
  time       text not null default '08:00' check (time ~ '^([01][0-9]|2[0-3]):(00|30)$'),
  days       int[] not null default '{0,1,2,3,4,5,6}',
  email_on   boolean not null default true,
  push_on    boolean not null default true,
  ahead      int not null default 7 check (ahead between 1 and 60),
  scope      text not null default 'all' check (scope in ('all', 'mine')),
  person     text,
  tz         text not null default 'America/New_York',
  updated_at timestamptz not null default now()
);
alter table public.notify_prefs enable row level security;
drop policy if exists "own prefs read" on public.notify_prefs;
drop policy if exists "own prefs add" on public.notify_prefs;
drop policy if exists "own prefs change" on public.notify_prefs;
create policy "own prefs read"   on public.notify_prefs for select to authenticated using (lower(email) = lower(auth.jwt() ->> 'email'));
create policy "own prefs add"    on public.notify_prefs for insert to authenticated with check (public.is_member() and lower(email) = lower(auth.jwt() ->> 'email'));
create policy "own prefs change" on public.notify_prefs for update to authenticated using (lower(email) = lower(auth.jwt() ->> 'email')) with check (lower(email) = lower(auth.jwt() ->> 'email'));
revoke all on public.notify_prefs from anon;
grant select, insert, update on public.notify_prefs to authenticated;
grant select on public.notify_prefs to service_role;

-- One digest per person per day
create table if not exists public.digest_sent (email text not null, day date not null, sent_at timestamptz not null default now(), primary key (email, day));
alter table public.digest_sent enable row level security;
revoke all on public.digest_sent from anon, authenticated;
grant select, insert on public.digest_sent to service_role;
drop table if exists public.digest_log;

-- Check every half hour so people can pick :00 or :30
select cron.unschedule(jobid) from cron.job where jobname = 'ebtwin-digest';
select cron.schedule('ebtwin-digest', '0,30 * * * *', $job$
  select net.http_post(
    url := 'https://eyiltflydxskkclwdzix.supabase.co/functions/v1/daily-digest',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-cron-secret', (select value from public.app_secrets where name = 'cron')),
    body := '{}'::jsonb,
    timeout_milliseconds := 30000);
$job$);

select jobname, schedule, active from cron.job where jobname = 'ebtwin-digest';
