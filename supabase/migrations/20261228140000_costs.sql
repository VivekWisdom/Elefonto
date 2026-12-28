-- What the service costs, who uses it, how it is doing, and answers to feedback, for the admin page.
-- Nothing in here says what anybody did or said: only how much was used, and on which day.
-- Every day in here is a day in India (Asia/Kolkata).

create function public.day_in_india()
returns date
language sql
stable
set search_path = ''
as $$
  select (now() at time zone 'Asia/Kolkata')::date;
$$;
revoke execute on function public.day_in_india() from public, anon, authenticated;
grant execute on function public.day_in_india() to service_role;

-- --- what was used, added up by day

create table public.costs (
  day date not null,
  -- Null: nobody's, such as a visitor's, or that of an account that was deleted.
  user_id bigint references public.users (id) on delete cascade,
  -- Fixed names (`core/prices.py`), so that no sentence, name or number can end up here.
  service text not null check (service ~ '^[a-z_]{1,30}$'),
  feature text not null check (feature ~ '^[a-z_]{1,30}$'),
  unit text not null check (unit ~ '^[a-z_]{1,30}$'),
  amount numeric(18, 3) not null check (amount >= 0),
  requests bigint not null check (requests >= 0)
);
create unique index costs_one_a_day
  on public.costs (day, user_id, service, feature, unit) nulls not distinct;
create index costs_user_id_idx on public.costs (user_id, day);

-- No policies on purpose: browsers never reach this table.
alter table public.costs enable row level security;
revoke all on public.costs from anon, authenticated, service_role;
grant select, insert, update, delete on public.costs to service_role;

-- Always in the same order, so that two calls that end at once never wait for each other in a circle.
create function public.add_costs(used jsonb)
returns void
language sql
set search_path = ''
as $$
  insert into public.costs (day, user_id, service, feature, unit, amount, requests)
  select public.day_in_india(), u.id, x.service, x.feature, x.unit, sum(x.amount), sum(x.requests)
  from jsonb_to_recordset(used) as x(
    user_id bigint, service text, feature text, unit text, amount numeric, requests bigint
  )
  left join public.users u on u.id = x.user_id
  group by u.id, x.service, x.feature, x.unit
  order by u.id, x.service, x.feature, x.unit
  on conflict (day, user_id, service, feature, unit) do update
    set amount = public.costs.amount + excluded.amount,
        requests = public.costs.requests + excluded.requests;
$$;
revoke execute on function public.add_costs(jsonb) from public, anon, authenticated;
grant execute on function public.add_costs(jsonb) to service_role;

-- What a deleted account used stays in the sums, as nobody's.
create function public.costs_outlive_an_account()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  with gone as (
    delete from public.costs where user_id = old.id
    returning day, service, feature, unit, amount, requests
  )
  insert into public.costs (day, user_id, service, feature, unit, amount, requests)
  select day, null, service, feature, unit, amount, requests from gone
  order by day, service, feature, unit
  on conflict (day, user_id, service, feature, unit) do update
    set amount = public.costs.amount + excluded.amount,
        requests = public.costs.requests + excluded.requests;
  return old;
end;
$$;
revoke execute on function public.costs_outlive_an_account() from public, anon, authenticated;
create trigger costs_outlive_an_account
  before delete on public.users
  for each row execute function public.costs_outlive_an_account();

-- For the daily clean-up.
create function public.forget_old_costs()
returns integer
language plpgsql
set search_path = ''
as $$
declare
  gone integer;
begin
  delete from public.costs where day < public.day_in_india() - interval '13 months';
  get diagnostics gone = row_count;
  return gone;
end;
$$;
revoke execute on function public.forget_old_costs() from public, anon, authenticated;
grant execute on function public.forget_old_costs() to service_role;

-- The sums, for everything or for one account. The prices come from `core/prices.py`, because only
-- amounts are kept: [{"service": …, "unit": …, "price": …}]. Without a price, `rupees` is null.
create function public.read_costs(prices jsonb, who bigint default null)
returns jsonb
language sql
stable
set search_path = ''
as $$
  with here as (
    select public.day_in_india() as today,
           date_trunc('month', public.day_in_india())::date as month
  ),
  priced as (
    select c.day, c.user_id, c.service, c.feature, c.unit, c.amount, c.requests,
           c.amount * p.price as rupees
    from public.costs c
    cross join here
    left join jsonb_to_recordset(prices) as p(service text, unit text, price numeric)
      on p.service = c.service and p.unit = c.unit
    where c.day >= least(here.month, here.today - 27) and (who is null or c.user_id = who)
  ),
  lately as (select priced.* from priced, here where priced.day >= here.today - 27)
  select jsonb_build_object(
    'since', (select min(day) from public.costs),
    'today', (select today from here),
    'rupees_today', (select coalesce(sum(rupees), 0) from priced, here where day = today),
    'rupees_month', (select coalesce(sum(rupees), 0) from priced, here where day >= month),
    'rupees_lately', (select coalesce(sum(rupees), 0) from lately),
    'rupees_nobody', (select coalesce(sum(rupees), 0) from lately where user_id is null),
    'days', (
      select coalesce(jsonb_agg(jsonb_build_object('day', day, 'rupees', rupees) order by day), '[]')
      from (select day, coalesce(sum(rupees), 0) as rupees from lately group by day) as each_day
    ),
    'parts', (
      select coalesce(jsonb_agg(to_jsonb(part)), '[]')
      from (
        select service, feature, unit, sum(amount) as amount, sum(requests) as requests,
               sum(rupees) as rupees
        from lately
        group by service, feature, unit
        order by service, feature, unit
      ) as part
    )
  );
$$;
revoke execute on function public.read_costs(jsonb, bigint) from public, anon, authenticated;
grant execute on function public.read_costs(jsonb, bigint) to service_role;

-- --- accounts

-- The last day on which they used the app, and never a time. Null: not since this column is there.
alter table public.users add column last_used_on date;
create index users_last_used_on_idx on public.users (last_used_on) where auth_user_id is not null;

create function public.used_today(who bigint)
returns void
language sql
set search_path = ''
as $$
  update public.users set last_used_on = public.day_in_india()
  where id = who and last_used_on is distinct from public.day_in_india();
$$;
revoke execute on function public.used_today(bigint) from public, anon, authenticated;
grant execute on function public.used_today(bigint) to service_role;

-- One page of accounts, 50 at a time, with what each cost in the last 28 days. `wanted` is a part of
-- an email: it isn't in the address of the request, and the exact one comes first.
create function public.list_accounts(
  prices jsonb, sorted text default 'newest', page integer default 0, wanted text default null
)
returns jsonb
language sql
stable
set search_path = ''
as $$
  with fitting as (
    select u.id, u.name, u.email, u.created_at, u.phone_access, u.is_owner, u.last_used_on
    from public.users u
    where u.auth_user_id is not null
      and (wanted is null or strpos(lower(u.email), lower(wanted)) > 0)
  ),
  spent as (
    select c.user_id, sum(c.amount * p.price) as rupees
    from public.costs c
    join jsonb_to_recordset(prices) as p(service text, unit text, price numeric)
      on p.service = c.service and p.unit = c.unit
    where c.day >= public.day_in_india() - 27 and c.user_id is not null
    group by c.user_id
  ),
  shown as (
    select f.*, coalesce(s.rupees, 0) as rupees
    from fitting f left join spent s on s.user_id = f.id
    order by
      wanted is not null and lower(f.email) = lower(wanted) desc,
      case when sorted = 'cost' then coalesce(s.rupees, 0) end desc,
      case when sorted = 'active' then f.last_used_on end desc nulls last,
      f.created_at desc,
      f.id
    limit 50 offset 50 * greatest(page, 0)
  )
  select jsonb_build_object(
    'total', (select count(*) from fitting),
    'accounts', (select coalesce(jsonb_agg(to_jsonb(shown)), '[]') from shown)
  );
$$;
revoke execute on function public.list_accounts(jsonb, text, integer, text)
  from public, anon, authenticated;
grant execute on function public.list_accounts(jsonb, text, integer, text) to service_role;

-- One account. Of its calls only how many it started this month: no samples, and no practice.
create function public.read_account(who bigint)
returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', u.id, 'name', u.name, 'email', u.email, 'created_at', u.created_at,
    'phone_access', u.phone_access, 'is_owner', u.is_owner, 'last_used_on', u.last_used_on,
    'calls_month', (
      select count(*)
      from public.calls c
      join public.people p on p.id = c.person_id
      where p.user_id = u.id and not c.is_sample and not c.incoming and not p.is_practice
        and c.created_at >= date_trunc('month', public.day_in_india()::timestamp)
          at time zone 'Asia/Kolkata'
    )
  )
  from public.users u
  where u.id = who and u.auth_user_id is not null;
$$;
revoke execute on function public.read_account(bigint) from public, anon, authenticated;
grant execute on function public.read_account(bigint) to service_role;

-- --- feedback that can be answered

alter table public.feedback
  -- Whether they were told, before they sent it, that their name and email go with it.
  add column named boolean not null default false,
  add column done_at timestamptz,
  add column reply text check (char_length(reply) between 1 and 1000),
  add column replied_at timestamptz,
  add column reply_read_at timestamptz;

create function public.write_feedback(who bigint, wrote text, version text, language text)
returns void
language sql
set search_path = ''
as $$
  insert into public.feedback (user_id, wrote, version, language, named)
  values (who, wrote, version, language, true);
$$;
revoke execute on function public.write_feedback(bigint, text, text, text)
  from public, anon, authenticated;
grant execute on function public.write_feedback(bigint, text, text, text) to service_role;

-- For the admin page: the open ones first, then the newest. What was written before people were told
-- has no name.
create function public.read_feedback()
returns jsonb
language sql
stable
set search_path = ''
as $$
  select coalesce(jsonb_agg(to_jsonb(shown)), '[]')
  from (
    select f.id, f.wrote, f.version, f.language, f.created_at,
           case when f.named then u.name end as name,
           case when f.named then u.email end as email,
           f.done_at is not null as done, f.reply, f.replied_at,
           f.reply_read_at is not null as was_read
    from public.feedback f
    join public.users u on u.id = f.user_id
    order by f.done_at is not null, f.created_at desc, f.id desc
    limit 100
  ) as shown;
$$;
revoke execute on function public.read_feedback() from public, anon, authenticated;
grant execute on function public.read_feedback() to service_role;

-- A new reply takes the place of the one before, is unread, and closes it. Without one it is only
-- marked, as done or as open again. False: it isn't there any more.
create function public.answer_feedback(which bigint, is_done boolean, answer text default null)
returns boolean
language sql
set search_path = ''
as $$
  with changed as (
    update public.feedback f
    set done_at = case when is_done then coalesce(f.done_at, now()) end,
        reply = coalesce(answer, f.reply),
        replied_at = case when answer is null then f.replied_at else now() end,
        reply_read_at = case when answer is null then f.reply_read_at end
    where f.id = which
    returning 1
  )
  select exists (select 1 from changed);
$$;
revoke execute on function public.answer_feedback(bigint, boolean, text)
  from public, anon, authenticated;
grant execute on function public.answer_feedback(bigint, boolean, text) to service_role;

-- For whoever wrote it: only what has a reply.
create function public.my_replies(who bigint)
returns jsonb
language sql
stable
set search_path = ''
as $$
  select coalesce(jsonb_agg(to_jsonb(mine)), '[]')
  from (
    select f.id, f.wrote, f.language, f.reply, f.replied_at, f.reply_read_at is not null as was_read
    from public.feedback f
    where f.user_id = who and f.reply is not null
    order by f.replied_at desc, f.id desc
    limit 10
  ) as mine;
$$;
revoke execute on function public.my_replies(bigint) from public, anon, authenticated;
grant execute on function public.my_replies(bigint) to service_role;

-- Only up to the reply that was on their screen: a newer one stays unread.
create function public.read_replies(who bigint, up_to timestamptz)
returns void
language sql
set search_path = ''
as $$
  update public.feedback set reply_read_at = now()
  where user_id = who and reply_read_at is null and replied_at <= up_to;
$$;
revoke execute on function public.read_replies(bigint, timestamptz) from public, anon, authenticated;
grant execute on function public.read_replies(bigint, timestamptz) to service_role;

-- --- how it is doing

-- When something ran the last time, such as the daily clean-up.
create table public.last_runs (
  what text primary key check (what ~ '^[a-z_]{1,30}$'),
  at timestamptz not null default now()
);
alter table public.last_runs enable row level security;
revoke all on public.last_runs from anon, authenticated, service_role;
grant select, insert, update on public.last_runs to service_role;

-- For the calls of today, and for `how_calls_ended`.
create index calls_created_at_idx on public.calls (created_at);

-- What stands at the top of the page. An account counts as active on a day, so nobody sees a time.
create function public.read_overview(prices jsonb)
returns jsonb
language sql
stable
set search_path = ''
as $$
  with here as (
    select public.day_in_india() as today,
           date_trunc('month', public.day_in_india())::date as month,
           public.day_in_india()::timestamp at time zone 'Asia/Kolkata' as midnight
  ),
  priced as (
    select c.day, c.amount * p.price as rupees
    from here
    join public.costs c on c.day >= here.month
    join jsonb_to_recordset(prices) as p(service text, unit text, price numeric)
      on p.service = c.service and p.unit = c.unit
  ),
  account as (
    select u.created_at, u.last_used_on from public.users u where u.auth_user_id is not null
  )
  select jsonb_build_object(
    'accounts', (select count(*) from account),
    'new_week', (select count(*) from account where created_at > now() - interval '7 days'),
    'active_today', (select count(*) from account, here where last_used_on >= today),
    'active_7', (select count(*) from account, here where last_used_on > today - 7),
    'active_28', (select count(*) from account, here where last_used_on > today - 28),
    'calls_today', (
      select count(*)
      from here
      join public.calls c on c.created_at >= here.midnight
      join public.people p on p.id = c.person_id
      where not c.is_sample and not c.incoming and not p.is_practice
    ),
    'rupees_today', (select coalesce(sum(rupees), 0) from priced, here where day = today),
    'rupees_month', (select coalesce(sum(rupees), 0) from priced),
    'open_feedback', (select count(*) from public.feedback where done_at is null),
    'faults_today', (
      select count(*) from here join public.faults f on f.created_at >= here.midnight
    )
  );
$$;
revoke execute on function public.read_overview(jsonb) from public, anon, authenticated;
grant execute on function public.read_overview(jsonb) to service_role;
