-- Accounts by name and email, who may use the phone line, a call that is going on, clubs, questions
-- made from recaps, and what people write to the maker of the app.

alter table public.users
  -- From Google, at each sign-in. Gone with the user, like everything else about them.
  add column email text check (char_length(email) <= 320),
  add column full_name text check (char_length(full_name) <= 200),
  -- How a message in their voice speaks of them. Null: they haven't said, so nothing is guessed.
  add column speaks_as text check (speaks_as in ('man', 'woman')),
  -- The owner of the app named this account: it may use the phone line.
  add column phone_access boolean not null default false;
create index users_email_idx on public.users (lower(email)) where email is not null;

-- Someone on the user's list is on the phone with the AI right now. Never a number, and nothing
-- that is said. Taken away by the daily clean-up.
create table public.line_calls (
  id uuid primary key default gen_random_uuid(),
  user_id bigint not null references public.users (id) on delete cascade,
  person_id bigint not null references public.people (id) on delete cascade,
  started_at timestamptz not null default now(),
  join_pressed_at timestamptz, -- the user wants to be put through
  told_agent_at timestamptz, -- the agent was told so, once
  ended_at timestamptz
);
create index line_calls_user_id_idx on public.line_calls (user_id, started_at desc);
create index line_calls_person_id_idx on public.line_calls (person_id, started_at desc);

alter table public.circles
  drop constraint circles_kind_check,
  add constraint circles_kind_check check (kind in ('family', 'friends', 'club')),
  add column busy jsonb not null default '[]'; -- training and match times: no calls then

-- A question for the user to ask, made from notes of a recap that the user may already see.
-- Shown only to the user. It goes with the call it came from.
create table public.asks (
  id bigint generated always as identity primary key,
  person_id bigint not null references public.people (id) on delete cascade,
  call_id uuid not null references public.calls (id) on delete cascade,
  english text not null check (char_length(english) between 1 and 200),
  texts jsonb not null default '{}', -- checked translations, by language
  created_at timestamptz not null default now(),
  used_at timestamptz
);
create index asks_person_id_idx on public.asks (person_id, created_at desc);
create index asks_call_id_idx on public.asks (call_id);

create table public.feedback (
  id bigint generated always as identity primary key,
  user_id bigint not null references public.users (id) on delete cascade,
  wrote text not null check (char_length(wrote) between 1 and 1000),
  version text not null default '' check (char_length(version) <= 60),
  language text not null check (char_length(language) = 2),
  created_at timestamptz not null default now()
);
create index feedback_user_id_idx on public.feedback (user_id);
create index feedback_created_at_idx on public.feedback (created_at desc);

-- No policies on purpose: browsers never reach these tables.
alter table public.line_calls enable row level security;
alter table public.asks enable row level security;
alter table public.feedback enable row level security;
revoke all on public.line_calls, public.asks, public.feedback from anon, authenticated;
grant select, insert, update, delete on public.line_calls, public.asks, public.feedback
  to service_role;

-- The owner names an account by its email. As a function, because the email then goes in the body
-- of the request and never in its address, which ends up in logs. False: nobody has signed in with it.
create function public.set_phone_access(wanted text, allowed boolean)
returns boolean
language plpgsql
set search_path = ''
as $$
begin
  update public.users set phone_access = allowed
  where lower(email) = lower(wanted) and auth_user_id is not null;
  return found;
end;
$$;
revoke execute on function public.set_phone_access(text, boolean) from public, anon, authenticated;
grant execute on function public.set_phone_access(text, boolean) to service_role;
