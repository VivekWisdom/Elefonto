set lock_timeout = '5s';

-- What calls to ordinary phones cost the user: an account in whole seconds and whole paise, and the
-- payments for it. Off without PHONE_MONEY=1. How it works: docs/phone-money.md.
--
-- The functions decide, not the server, because two calls can start at the same moment. Each one locks
-- the account's row first, so that they wait for each other. Everything counts once, however often and
-- in whatever order it arrives. The numbers (how long, how much, how many) come from
-- `core/phone_money.py`. The same functions for tests are in `tests/fake_money.py`.

-- --- minutes that somebody has

-- A payment. It outlives the account, with nobody's name: money came in, and that has to stay known.
create table public.phone_payments (
  id uuid primary key default gen_random_uuid(), -- Razorpay gets it as our reference
  user_id bigint references public.users (id) on delete set null,
  plan text not null check (plan ~ '^[a-z0-9_]{1,30}$'),
  -- As it was offered. A plan that changes later changes nothing here.
  seconds integer not null check (seconds > 0 and seconds % 60 = 0),
  days integer not null check (days > 0),
  paise integer not null check (paise > 0),
  made_at timestamptz not null default now(),
  link_id text check (char_length(link_id) <= 100),
  payment_id text unique check (char_length(payment_id) <= 100),
  paid_at timestamptz,
  -- For the owner to look into: another amount, paid twice, or the account was gone.
  problem text check (problem in ('wrong', 'nobody', 'twice'))
);
create index phone_payments_user_id_idx on public.phone_payments (user_id, made_at);

-- Money that went back. It can arrive before the news of the payment itself.
create table public.phone_refunds (
  id text primary key check (char_length(id) <= 100),
  payment_id text not null check (char_length(payment_id) <= 100),
  paise integer not null check (paise > 0),
  seconds integer not null default 0 check (seconds >= 0), -- what it took back
  at timestamptz not null default now()
);
create index phone_refunds_payment_id_idx on public.phone_refunds (payment_id);

-- Minutes from one payment, or the free ones of one month. What ends first is used first.
create table public.phone_minutes (
  id uuid primary key default gen_random_uuid(),
  user_id bigint not null references public.users (id) on delete cascade,
  payment uuid unique references public.phone_payments (id), -- null: free ones
  month date, -- of the free ones, in India
  seconds integer not null check (seconds > 0),
  used integer not null default 0 check (used >= 0),
  taken integer not null default 0 check (taken >= 0), -- after a refund
  starts_at timestamptz not null default now(),
  ends_at timestamptz not null,
  -- Whatever goes wrong elsewhere: nobody uses more than they have.
  constraint phone_minutes_enough check (used + taken <= seconds),
  constraint phone_minutes_free check ((payment is null) = (month is not null)),
  unique (user_id, month)
);

-- --- calls

-- Who rang whom, for how long and what it cost us. Never a number or a word.
create table public.phone_costs (
  id uuid primary key, -- the call's
  user_id bigint references public.users (id) on delete set null,
  person_id bigint references public.people (id) on delete set null,
  way text not null check (way ~ '^[a-z_]{1,30}$'),
  started_at timestamptz not null default now(),
  held integer not null check (held >= 0), -- seconds set aside
  held_until timestamptz not null, -- after that they are free again, also if nobody ever says so
  is_open boolean not null default true,
  -- The parts are kept apart, and each only grows. So reports can come twice and in any order.
  agent_seconds integer not null default 0 check (agent_seconds >= 0),
  talk_seconds integer not null default 0 check (talk_seconds >= 0),
  agent_counts integer not null default 0 check (agent_counts >= 0), -- seconds, as they are billed
  talk_counts integer not null default 0 check (talk_counts >= 0),
  agent_paise integer not null default 0 check (agent_paise >= 0), -- what it cost us
  talk_paise integer not null default 0 check (talk_paise >= 0),
  used integer not null default 0 check (used >= 0), -- taken from the user's minutes
  over integer not null default 0 check (over >= 0), -- more than they had, so it is ours
  settled_at timestamptz,
  constraint phone_costs_adds_up check (used + over = agent_counts + talk_counts)
);
create index phone_costs_user_id_idx on public.phone_costs (user_id, started_at);
create index phone_costs_person_id_idx on public.phone_costs (person_id);
create index phone_costs_started_at_idx on public.phone_costs (started_at)
  include (is_open, agent_paise, talk_paise);

-- Days on which the limit for all accounts together was reached, so that the owner is told once.
create table public.phone_full_days (
  day date primary key,
  told_at timestamptz not null default now()
);

-- No policies on purpose: browsers never reach these tables.
alter table public.phone_payments enable row level security;
alter table public.phone_refunds enable row level security;
alter table public.phone_minutes enable row level security;
alter table public.phone_costs enable row level security;
alter table public.phone_full_days enable row level security;
revoke all on public.phone_payments, public.phone_refunds, public.phone_minutes, public.phone_costs,
  public.phone_full_days from anon, authenticated, service_role;
grant select, insert, update, delete on public.phone_payments, public.phone_refunds,
  public.phone_minutes, public.phone_costs, public.phone_full_days to service_role;

-- --- what the functions below share

-- The free minutes of this month, once.
create function public.give_free_minutes(who bigint, free integer)
returns boolean
language sql
set search_path = ''
as $$
  with given as (
    insert into public.phone_minutes (user_id, month, seconds, ends_at)
    select u.id, date_trunc('month', public.day_in_india())::date, free,
           (date_trunc('month', public.day_in_india()::timestamp) + interval '1 month')
             at time zone 'Asia/Kolkata'
    from public.users u
    where u.id = who and free > 0
    on conflict (user_id, month) do nothing
    returning 1
  )
  select exists (select 1 from given);
$$;
revoke execute on function public.give_free_minutes(bigint, integer) from public, anon, authenticated;
grant execute on function public.give_free_minutes(bigint, integer) to service_role;

-- Seconds that a new call could have now: what is left, without what other calls have set aside.
create function public.phone_seconds_left(who bigint)
returns integer
language sql
stable
set search_path = ''
as $$
  select greatest(0, (
    select coalesce(sum(m.seconds - m.used - m.taken), 0)
    from public.phone_minutes m
    where m.user_id = who and m.starts_at <= now() and m.ends_at > now()
  ) - (
    select coalesce(sum(c.held), 0)
    from public.phone_costs c
    where c.user_id = who and c.is_open and c.held_until > now()
  ))::integer;
$$;
revoke execute on function public.phone_seconds_left(bigint) from public, anon, authenticated;
grant execute on function public.phone_seconds_left(bigint) to service_role;

-- --- a call

-- What the rules against misuse look at (`why_not` in core/phone_money.py). `person` and `call` are
-- left out of what is counted: ringing the same person again is no new person.
create function public.phone_money_facts(
  who bigint, person bigint, call uuid, free integer, short integer, open_paise integer
)
returns jsonb
language plpgsql
set search_path = ''
as $$
declare
  first_paid timestamptz;
begin
  perform public.give_free_minutes(who, free);
  select min(m.starts_at) into first_paid
  from public.phone_minutes m where m.user_id = who and m.payment is not null;
  return jsonb_build_object(
    'left', public.phone_seconds_left(who),
    'open', (
      select count(*) from public.phone_costs c
      where c.user_id = who and c.id is distinct from call and c.is_open and c.held_until > now()
    ),
    -- Somebody who was deleted since still counts, each as one more.
    'people', (
      select count(distinct c.person_id) + count(*) filter (where c.person_id is null)
      from public.phone_costs c
      where c.user_id = who and c.started_at > now() - interval '1 hour'
        and c.person_id is distinct from person
    ),
    'short', (
      select count(*) from public.phone_costs c
      where c.user_id = who and c.started_at > now() - interval '1 hour'
        and c.agent_seconds + c.talk_seconds between 1 and short
    ),
    'first_day', (
      select coalesce(sum(c.used + c.over), 0) from public.phone_costs c
      where c.user_id = who and c.started_at >= first_paid
        and first_paid > now() - interval '1 day'
    ),
    -- A call whose end we don't know yet counts as if the AI had spoken for as long as it may.
    'everyone', (
      select coalesce(sum(c.agent_paise + c.talk_paise + case when c.is_open then open_paise else 0 end), 0)
      from public.phone_costs c
      where c.started_at >= public.day_in_india()::timestamp at time zone 'Asia/Kolkata'
    )
  );
end;
$$;
revoke execute on function public.phone_money_facts(bigint, bigint, uuid, integer, integer, integer)
  from public, anon, authenticated;
grant execute on function public.phone_money_facts(bigint, bigint, uuid, integer, integer, integer)
  to service_role;

-- Sets aside up to `most` seconds for one call. 'held', also when asked again. 'over': this call is over
-- already. 'busy': another one goes on. 'no_minutes': fewer than `enough` are left.
create function public.hold_phone_money(
  who bigint, person bigint, call uuid, way text, most integer, enough integer, spare integer,
  free integer
)
returns text
language plpgsql
set search_path = ''
as $$
declare
  owner boolean;
  known public.phone_costs;
  has integer;
begin
  -- Everything about one account waits here for its turn.
  select u.is_owner into owner from public.users u where u.id = who for no key update;
  if not found then
    return 'no_minutes';
  end if;
  select c.* into known from public.phone_costs c where c.id = call;
  if found then
    return case when known.user_id = who and known.is_open and known.held_until > now()
      then 'held' else 'over' end;
  end if;
  perform public.give_free_minutes(who, free);
  if owner then
    has := most;
  else
    if exists (
      select 1 from public.phone_costs c
      where c.user_id = who and c.is_open and c.held_until > now()
    ) then
      return 'busy';
    end if;
    has := least(most, public.phone_seconds_left(who));
    if has < enough then
      return 'no_minutes';
    end if;
  end if;
  insert into public.phone_costs (id, user_id, person_id, way, held, held_until)
  select call, who, (select p.id from public.people p where p.id = person and p.user_id = who),
         way, has, now() + make_interval(secs => has + spare);
  return 'held';
end;
$$;
revoke execute on function public.hold_phone_money(
  bigint, bigint, uuid, text, integer, integer, integer, integer
) from public, anon, authenticated;
grant execute on function public.hold_phone_money(
  bigint, bigint, uuid, text, integer, integer, integer, integer
) to service_role;

-- What a call took. Of each part only what is more than we knew is new, so it may come twice, late, after
-- a release, or in pieces. 'new', 'again', or 'unknown' for a call that nothing was set aside for.
create function public.settle_phone_money(
  call uuid, agent_s integer, talk_s integer, agent_c integer, talk_c integer, agent_p integer,
  talk_p integer
)
returns text
language plpgsql
set search_path = ''
as $$
declare
  whose bigint;
  c public.phone_costs;
  one public.phone_minutes;
  rest integer;
  part integer;
  took integer := 0;
begin
  select x.user_id into whose from public.phone_costs x where x.id = call;
  if not found then
    return 'unknown';
  end if;
  perform 1 from public.users u where u.id = whose for no key update;
  select x.* into c from public.phone_costs x where x.id = call for update;
  if not found then
    return 'unknown';
  end if;
  rest := greatest(c.agent_counts, agent_c) + greatest(c.talk_counts, talk_c)
    - c.agent_counts - c.talk_counts;
  if rest = 0 and c.settled_at is not null then
    return 'again';
  end if;
  -- From what they had when it began, also if that has ended since. Never from what they bought later.
  for one in
    select m.* from public.phone_minutes m
    where m.user_id = c.user_id and m.starts_at <= c.started_at and m.ends_at > c.started_at
      and m.used + m.taken < m.seconds
    order by m.ends_at, m.starts_at, m.id
  loop
    exit when took = rest;
    part := least(rest - took, one.seconds - one.used - one.taken);
    update public.phone_minutes m set used = m.used + part where m.id = one.id;
    took := took + part;
  end loop;
  update public.phone_costs x
  set is_open = false,
      settled_at = coalesce(x.settled_at, now()),
      agent_seconds = greatest(x.agent_seconds, agent_s),
      talk_seconds = greatest(x.talk_seconds, talk_s),
      agent_counts = greatest(x.agent_counts, agent_c),
      talk_counts = greatest(x.talk_counts, talk_c),
      agent_paise = greatest(x.agent_paise, agent_p),
      talk_paise = greatest(x.talk_paise, talk_p),
      used = x.used + took,
      over = x.over + rest - took
  where x.id = call;
  return 'new';
end;
$$;
revoke execute on function public.settle_phone_money(
  uuid, integer, integer, integer, integer, integer, integer
) from public, anon, authenticated;
grant execute on function public.settle_phone_money(
  uuid, integer, integer, integer, integer, integer, integer
) to service_role;

-- --- payments

-- Takes back what a refund paid for, as far as it isn't used. A part of the money takes the same part
-- of the minutes, in steps of 30 seconds. Only for the two functions below, which hold the locks.
create function public.take_back_minutes(pay text)
returns boolean
language plpgsql
set search_path = ''
as $$
declare
  p public.phone_payments;
  r public.phone_refunds;
  back bigint := 0;
  wanted integer;
  part integer;
begin
  select x.* into p from public.phone_payments x where x.payment_id = pay;
  if not found then
    return false;
  end if;
  for r in
    select x.* from public.phone_refunds x where x.payment_id = pay order by x.at, x.id
  loop
    back := back + r.paise;
    wanted := least(p.seconds, ceil(p.seconds * back::numeric / p.paise / 30) * 30);
    part := 0;
    update public.phone_minutes m
    set taken = greatest(m.taken, least(wanted, m.seconds - m.used))
    from (select x.id, x.taken from public.phone_minutes x where x.payment = p.id) as before
    where m.id = before.id
    returning m.taken - before.taken into part;
    if part > 0 then
      update public.phone_refunds x set seconds = x.seconds + part where x.id = r.id;
    end if;
  end loop;
  return true;
end;
$$;
revoke execute on function public.take_back_minutes(text) from public, anon, authenticated;
grant execute on function public.take_back_minutes(text) to service_role;

-- Razorpay says that our payment `ours` was paid. 'added', 'again', 'unknown', or once each what the
-- owner has to look into: 'wrong' (amount, currency or link), 'nobody' (the account is gone), 'twice'.
create function public.pay_phone_money(
  ours uuid, link text, pay text, amount bigint, currency text
)
returns text
language plpgsql
set search_path = ''
as $$
declare
  whose bigint;
  p public.phone_payments;
begin
  perform pg_advisory_xact_lock(hashtextextended(pay, 0)); -- so that a refund at this moment waits
  select x.user_id into whose from public.phone_payments x where x.id = ours;
  perform 1 from public.users u where u.id = whose for no key update;
  select x.* into p from public.phone_payments x where x.id = ours for update;
  if not found then
    return 'unknown';
  end if;
  if p.paid_at is not null then
    if p.payment_id = pay or p.problem = 'twice' then
      return 'again';
    end if;
    update public.phone_payments x set problem = 'twice' where x.id = ours;
    return 'twice';
  end if;
  -- We may not know the link yet: Razorpay made it, and its answer to us was lost.
  if amount <> p.paise or currency <> 'INR' or p.link_id <> link then
    if p.problem = 'wrong' then
      return 'again';
    end if;
    update public.phone_payments x set problem = 'wrong' where x.id = ours;
    return 'wrong';
  end if;
  update public.phone_payments x
  set paid_at = now(), payment_id = pay, link_id = coalesce(x.link_id, link),
      problem = case when p.user_id is null then 'nobody' end
  where x.id = ours;
  if p.user_id is null then
    return 'nobody';
  end if;
  insert into public.phone_minutes (user_id, payment, seconds, ends_at)
  values (p.user_id, p.id, p.seconds, now() + make_interval(days => p.days));
  perform public.take_back_minutes(pay);
  return 'added';
end;
$$;
revoke execute on function public.pay_phone_money(uuid, text, text, bigint, text)
  from public, anon, authenticated;
grant execute on function public.pay_phone_money(uuid, text, text, bigint, text) to service_role;

-- Money went back. False if we knew. It is kept also when we don't know the payment yet.
create function public.refund_phone_money(refund text, pay text, amount bigint)
returns boolean
language plpgsql
set search_path = ''
as $$
declare
  whose bigint;
begin
  perform pg_advisory_xact_lock(hashtextextended(pay, 0));
  select x.user_id into whose from public.phone_payments x where x.payment_id = pay;
  perform 1 from public.users u where u.id = whose for no key update;
  insert into public.phone_refunds (id, payment_id, paise) values (refund, pay, amount)
  on conflict (id) do nothing;
  if not found then
    return false;
  end if;
  perform public.take_back_minutes(pay);
  return true;
end;
$$;
revoke execute on function public.refund_phone_money(text, text, bigint) from public, anon, authenticated;
grant execute on function public.refund_phone_money(text, text, bigint) to service_role;

-- --- what the user sees

-- What is left, the plan that ends last, and the newest 50 lines. A name only while that person is there.
create function public.read_phone_money(who bigint, free integer)
returns jsonb
language plpgsql
set search_path = ''
as $$
begin
  perform public.give_free_minutes(who, free);
  return jsonb_build_object(
    'left', public.phone_seconds_left(who),
    'plan', (
      select jsonb_build_object('key', p.plan, 'until', m.ends_at)
      from public.phone_minutes m
      join public.phone_payments p on p.id = m.payment
      where m.user_id = who and m.ends_at > now() and m.taken < m.seconds
      order by m.ends_at desc, m.id
      limit 1
    ),
    'lines', (
      select coalesce(jsonb_agg(to_jsonb(line) order by line.at desc, line.kind), '[]')
      from (
        select every.* from (
          select m.starts_at as at, case when m.payment is null then 'free' else 'bought' end as kind,
                 m.seconds, p.paise, null::text as name
          from public.phone_minutes m
          left join public.phone_payments p on p.id = m.payment
          where m.user_id = who
          union all
          -- What was more than they had is ours, and only the owner sees it.
          select c.started_at, 'used', c.used + case when u.is_owner then c.over else 0 end, null,
                 x.name
          from public.phone_costs c
          join public.users u on u.id = c.user_id
          left join public.people x on x.id = c.person_id and x.user_id = who
          where c.user_id = who and (c.used > 0 or u.is_owner and c.over > 0)
          union all
          select r.at, 'given_back', r.seconds, r.paise, null
          from public.phone_refunds r
          join public.phone_payments p on p.payment_id = r.payment_id
          where p.user_id = who
        ) as every
        order by every.at desc, every.kind
        limit 50
      ) as line
    )
  );
end;
$$;
revoke execute on function public.read_phone_money(bigint, integer) from public, anon, authenticated;
grant execute on function public.read_phone_money(bigint, integer) to service_role;

-- For the daily clean-up. Calls of a deleted account stay for 40 days with nobody's name, until a
-- month's bill was compared. Everyone else's go after 13 months, as costs do. Paid payments stay.
create function public.forget_old_phone_money()
returns integer
language plpgsql
set search_path = ''
as $$
declare
  gone integer;
begin
  delete from public.phone_costs c
  where c.started_at < now() - interval '13 months'
    or (c.user_id is null and c.started_at < now() - interval '40 days');
  get diagnostics gone = row_count;
  delete from public.phone_minutes m where m.ends_at < now() - interval '13 months';
  delete from public.phone_payments p
  where p.paid_at is null and p.problem is null and p.made_at < now() - interval '90 days';
  delete from public.phone_full_days d where d.day < public.day_in_india() - 90;
  return gone;
end;
$$;
revoke execute on function public.forget_old_phone_money() from public, anon, authenticated;
grant execute on function public.forget_old_phone_money() to service_role;
