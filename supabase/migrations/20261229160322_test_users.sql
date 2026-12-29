-- More names for the way in at /judges, made on the admin page. Each has a password and a last day.

create table public.test_users (
  id bigint generated always as identity primary key,
  name text not null check (name = lower(btrim(name)) and char_length(name) between 2 and 40),
  -- With its own salt. The password itself is shown once, to whoever makes it, and stands nowhere.
  password_hash text not null check (char_length(password_hash) between 60 and 200),
  ends_on date not null, -- the last day, in India. Their spaces end with it
  created_at timestamptz not null default now(),
  unique (name)
);

-- No policies on purpose: browsers never reach this table. Nothing in a row is ever changed.
alter table public.test_users enable row level security;
revoke all on public.test_users from anon, authenticated, service_role;
grant select, insert, delete on public.test_users to service_role;

-- With which of them a space was opened. Empty for the judges' own. No foreign key: a number that is
-- gone matches nobody, which is what it should do.
alter table public.users
  add column test_user_id bigint;
