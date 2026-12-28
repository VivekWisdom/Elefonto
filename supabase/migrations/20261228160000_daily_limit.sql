set lock_timeout = '5s';

-- The most that the service may cost in a day, in rupees: for everyone together, and for each account.
-- Without a row there is no limit, and that is how it starts. A day is one in India.

create table public.daily_limits (
  whose text primary key check (whose in ('everyone', 'each')),
  rupees integer not null check (rupees between 1 and 1000000),
  changed_at timestamptz not null default now(),
  -- The last day on which the owner was told how much of it is used, and how much that was, in percent.
  told_on date,
  told_percent smallint check (told_percent in (80, 100)),
  -- After a notification that reached nobody: not before this moment again.
  tell_after timestamptz
);

-- No policies on purpose: browsers never reach this table.
alter table public.daily_limits enable row level security;
revoke all on public.daily_limits from anon, authenticated, service_role;
grant select, insert, update, delete on public.daily_limits to service_role;

-- What everyone together used today, and which accounts have reached the amount for each. Nothing is
-- added up while no limit is set. The prices come from `core/prices.py`, as for `read_costs`.
create function public.read_daily_limits(prices jsonb)
returns jsonb
language sql
stable
set search_path = ''
as $$
  with spent as (
    select c.user_id, sum(c.amount * p.price) as rupees
    from public.costs c
    join jsonb_to_recordset(prices) as p(service text, unit text, price numeric)
      on p.service = c.service and p.unit = c.unit
    where c.day = public.day_in_india() and exists (select 1 from public.daily_limits)
    group by c.user_id
  )
  select jsonb_build_object(
    'day', public.day_in_india(),
    'everyone', (select l.rupees from public.daily_limits l where l.whose = 'everyone'),
    'each', (select l.rupees from public.daily_limits l where l.whose = 'each'),
    'spent', (select coalesce(sum(s.rupees), 0) from spent s),
    'over', (
      select coalesce(jsonb_agg(s.user_id order by s.user_id), '[]')
      from spent s
      join public.users u on u.id = s.user_id
      join public.daily_limits l on l.whose = 'each'
      where s.rupees >= l.rupees and not u.is_owner
    )
  );
$$;
revoke execute on function public.read_daily_limits(jsonb) from public, anon, authenticated;
grant execute on function public.read_daily_limits(jsonb) to service_role;

-- 80 or 100 if everyone together has just come that far, and 0 otherwise. It is marked in the same
-- step, so of two calls that end at once only one is answered: the other waits for the row, and then
-- finds it marked. Changing the amount clears the mark, and the server takes it back if its notification
-- reached nobody.
create function public.news_of_daily_limit(prices jsonb)
returns smallint
language plpgsql
set search_path = ''
as $$
declare
  today date := public.day_in_india();
  most integer;
  spent numeric;
  reached smallint;
begin
  select l.rupees into most from public.daily_limits l where l.whose = 'everyone';
  if most is null then
    return 0;
  end if;
  select coalesce(sum(c.amount * p.price), 0) into spent
  from public.costs c
  join jsonb_to_recordset(prices) as p(service text, unit text, price numeric)
    on p.service = c.service and p.unit = c.unit
  where c.day = today;
  reached := case when spent >= most then 100 when spent >= most * 0.8 then 80 end;
  if reached is null then
    return 0;
  end if;
  update public.daily_limits l
  set told_on = today, told_percent = reached
  where l.whose = 'everyone'
    and l.rupees = most
    and (l.tell_after is null or l.tell_after <= now())
    and (l.told_on is distinct from today or l.told_percent < reached);
  return case when found then reached else 0 end;
end;
$$;
revoke execute on function public.news_of_daily_limit(jsonb) from public, anon, authenticated;
grant execute on function public.news_of_daily_limit(jsonb) to service_role;
