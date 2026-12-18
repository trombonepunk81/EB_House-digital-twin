-- EB House Twin: change history. Paste into SQL Editor and Run. Safe to run again.
--
-- Every time a record changes, from any device, the new version is added to public.record_history
-- with who made the change and when. Nothing in it is ever edited; rows older than 3 years are
-- removed nightly (pg_cron job 'ebtwin-history-trim'), like Tandem's 3-year history.
-- The first run also saves a 'baseline' copy of everything as it is today.
--
-- Handy for analytics, e.g. every version of one task:
--   select changed_at, changed_by, data->>'status', data->>'due' from record_history where kind = 'task' and id = '<id>' order by changed_at;

create table if not exists public.record_history (
  hid        bigint generated always as identity primary key,
  kind       text not null,                  -- task | asset | ref | config
  id         text not null,
  op         text not null,                  -- baseline | insert | update | delete
  data       jsonb,                          -- the record after the change (null when deleted)
  changed_by text,                           -- email of whoever made the change
  changed_at timestamptz not null default clock_timestamp()
);
create index if not exists record_history_item on public.record_history (kind, id, changed_at);
create index if not exists record_history_time on public.record_history (changed_at);

create or replace function public.records_history() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'UPDATE' and new.data is not distinct from old.data and new.deleted = old.deleted then
    return null;                               -- a re-save with nothing changed: nothing to record
  end if;
  insert into public.record_history (kind, id, op, data, changed_by)
  values (new.kind, new.id,
          case when new.deleted then 'delete' when tg_op = 'INSERT' then 'insert' else 'update' end,
          case when new.deleted then null else new.data end,
          new.updated_by);
  return null;
end $$;
revoke all on function public.records_history() from public;

drop trigger if exists records_history on public.records;
create trigger records_history after insert or update on public.records
  for each row execute function public.records_history();

-- Baseline: everything as it is right now (only once)
insert into public.record_history (kind, id, op, data, changed_by)
select r.kind, r.id, 'baseline', case when r.deleted then null else r.data end, r.updated_by
from public.records r
where not exists (select 1 from public.record_history where op = 'baseline');

-- Members can read it; nobody can change it from the app
alter table public.record_history enable row level security;
drop policy if exists "members read history" on public.record_history;
create policy "members read history" on public.record_history for select to authenticated using (public.is_member());
revoke all on public.record_history from anon;
revoke insert, update, delete on public.record_history from authenticated;
grant select on public.record_history to authenticated;
grant select, insert, delete on public.record_history to service_role;

-- One row per task version, ready for charts (completed date, due date, status, who…)
create or replace view public.task_history with (security_invoker = true) as
select h.changed_at, h.changed_by, h.op, h.id as task_id,
       h.data->>'title'    as title,
       h.data->>'status'   as status,
       h.data->>'typeId'   as type_id,
       h.data->>'assignee' as assignee,
       h.data->>'priority' as priority,
       nullif(h.data->>'due', '')::date as due,
       h.data->>'assetId'  as asset_id,
       to_timestamp((h.data->>'created')::bigint / 1000.0) as created_at,
       to_timestamp((h.data->>'doneAt')::bigint / 1000.0)  as done_at
from public.record_history h
where h.kind = 'task';
grant select on public.task_history to authenticated;

-- Keep 3 years
select cron.unschedule('ebtwin-history-trim') where exists (select 1 from cron.job where jobname = 'ebtwin-history-trim');
select cron.schedule('ebtwin-history-trim', '17 4 * * *', $$delete from public.record_history where changed_at < now() - interval '3 years'$$);
