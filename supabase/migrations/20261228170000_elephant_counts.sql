set lock_timeout = '5s';

-- How the elephant on Today does, for his maker: counts, and the sentences that users chose to send.
-- Neither table knows a user, a person or a call. Every day in here is a day in India (Asia/Kolkata).

-- --- counts

create table public.elephant_counts (
  -- For a language and a task it is the Monday of that week, so that no row says on which day
  -- somebody used one of them.
  day date not null,
  -- Added up three times: for everything, by language, and by task. Which language and which task
  -- belonged together is never kept.
  part text not null check (part in ('all', 'language', 'task')),
  -- Fixed names (`core/tell.py`, `core/language.py`), so that no sentence or name fits in here.
  name text not null check (name ~ '^[a-z_]{1,20}$'),
  what text not null check (
    what in ('understood', 'who', 'again', 'cannot', 'silent', 'pressed', 'closed', 'wrong')
  ),
  times bigint not null check (times > 0),
  primary key (day, part, name, what)
);

-- No policies on purpose: browsers never reach these tables.
alter table public.elephant_counts enable row level security;
revoke all on public.elephant_counts from anon, authenticated, service_role;
grant select, insert, update, delete on public.elephant_counts to service_role;

-- Always in the same order, so that two at once never wait for each other in a circle.
create function public.count_elephant(spoken text, asked text, happened text)
returns void
language sql
set search_path = ''
as $$
  with here as (
    select public.day_in_india() as today,
           public.day_in_india()
             - (extract(isodow from public.day_in_india())::integer - 1) as monday
  )
  insert into public.elephant_counts (day, part, name, what, times)
  select new_row.day, new_row.part, new_row.name, happened, 1
  from here
  cross join lateral (
    values (here.today, 'all', 'all'),
           (here.monday, 'language', spoken),
           (here.monday, 'task', asked)
  ) as new_row(day, part, name)
  order by new_row.part
  on conflict (day, part, name, what) do update
    set times = public.elephant_counts.times + 1;
$$;
revoke execute on function public.count_elephant(text, text, text)
  from public, anon, authenticated;
grant execute on function public.count_elephant(text, text, text) to service_role;

-- This week and the three before it. A language or a task with fewer than 5 sentences in that time is
-- added to 'other'. That makes it harder to guess who it was, and no more: the five are sentences, not
-- people, so with few users they can all be one person's.
create function public.read_elephant()
returns jsonb
language sql
stable
set search_path = ''
as $$
  with here as (
    select public.day_in_india()
             - (extract(isodow from public.day_in_india())::integer - 1) - 21 as since
  ),
  lately as (
    select c.day, c.part, c.name, c.what, c.times,
           c.what in ('understood', 'who', 'again', 'cannot', 'silent') as is_sentence
    from public.elephant_counts c
    cross join here
    where c.day >= here.since
  ),
  enough as (
    select part, name
    from lately
    where is_sentence
    group by part, name
    having sum(times) >= 5
  ),
  grouped as (
    select l.part, case when e.name is null then 'other' else l.name end as shown, l.what,
           sum(l.times) as times
    from lately l
    left join enough e on e.part = l.part and e.name = l.name
    where l.part <> 'all'
    group by l.part, case when e.name is null then 'other' else l.name end, l.what
  ),
  each_one as (
    select part, shown, jsonb_object_agg(what, times) as counts
    from grouped
    group by part, shown
  )
  select jsonb_build_object(
    'since', (select since from here),
    'all', (
      select coalesce(jsonb_object_agg(what, times), '{}'::jsonb)
      from (select what, sum(times) as times from lately where part = 'all' group by what) as summed
    ),
    'days', (
      select coalesce(
        jsonb_agg(
          jsonb_build_object('day', day, 'told', told, 'understood', understood) order by day
        ),
        '[]'::jsonb
      )
      from (
        select day, sum(times) as told,
               coalesce(sum(times) filter (where what = 'understood'), 0) as understood
        from lately
        where part = 'all' and is_sentence
        group by day
      ) as each_day
    ),
    'languages', (
      select coalesce(jsonb_object_agg(shown, counts), '{}'::jsonb)
      from each_one
      where part = 'language'
    ),
    'tasks', (
      select coalesce(jsonb_object_agg(shown, counts), '{}'::jsonb)
      from each_one
      where part = 'task'
    )
  );
$$;
revoke execute on function public.read_elephant() from public, anon, authenticated;
grant execute on function public.read_elephant() to service_role;

-- --- sentences

-- Only after "That's wrong" and a yes to this very text. The names we know are taken out first, and
-- it isn't saved who sent it: no account, no time, and a number that is random. With few users the
-- words, the language and the day can still let someone guess. It goes after 30 days
-- (`forget_old` in `stores/elephant.py`), or as soon as it is deleted on the admin page.
create table public.elephant_sentences (
  id uuid primary key,
  day date not null default public.day_in_india(),
  said text not null check (char_length(said) between 1 and 500),
  language text not null check (language ~ '^[a-z]{2}$'),
  outcome text not null check (outcome ~ '^[a-z_]{1,20}$'),
  task text check (task ~ '^[a-z_]{1,20}$')
);
create index elephant_sentences_day_idx on public.elephant_sentences (day);

alter table public.elephant_sentences enable row level security;
revoke all on public.elephant_sentences from anon, authenticated, service_role;
grant select, insert, delete on public.elephant_sentences to service_role;
