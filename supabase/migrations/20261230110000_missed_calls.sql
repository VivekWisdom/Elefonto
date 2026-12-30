set lock_timeout = '5s';

-- Someone on a user's list rang our number for missed calls. Whose list, who, and when. Never a number, and
-- nothing about anyone who is on no list. One row for each person: a hundred calls only move its time on.
create table public.missed_calls (
  id uuid primary key default gen_random_uuid(),
  user_id bigint not null references public.users (id) on delete cascade,
  person_id bigint not null unique references public.people (id) on delete cascade,
  at timestamptz not null,
  told_at timestamptz -- when the user's phones and browsers were told last. Null: not yet
);
create index missed_calls_user_id_idx on public.missed_calls (user_id);

-- No policies on purpose: browsers never reach this table.
alter table public.missed_calls enable row level security;
revoke all on public.missed_calls from anon, authenticated;
grant select, insert, update, delete on public.missed_calls to service_role;

-- Once the two have talked it is settled, whichever part of the app noted that they did.
create function public.forget_missed_call()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  delete from public.missed_calls where person_id = new.id and at <= new.last_talked_at;
  return null;
end;
$$;
revoke execute on function public.forget_missed_call() from public, anon, authenticated;
create trigger forget_missed_call
  after update of last_talked_at on public.people
  for each row
  when (new.last_talked_at is distinct from old.last_talked_at)
  execute function public.forget_missed_call();
