set lock_timeout = '5s';

-- The guard: an AI answers a stranger before the phone of an account rings. Off without GUARD=1, and
-- nothing reads or writes any of this then.

-- One call. What happened, which signs of danger were seen (fixed names), and at most one short message
-- that the caller was told would be passed on. Never a number, a recording or a transcript.
create table public.guard_calls (
  id uuid primary key default gen_random_uuid(),
  call_id uuid not null, -- the same in the copy of everyone who is told. In the account's own row it is `id`
  user_id bigint not null references public.users (id) on delete cascade, -- whose list this row is on
  person_id bigint references public.people (id) on delete cascade, -- whose phone it was. Null: the user's own
  created_at timestamptz not null default now(),
  language text not null check (language ~ '^[a-z]{2}$'),
  finds_language boolean not null default false,
  state text not null default 'waiting' check (state ~ '^[a-z_]{1,30}$'),
  outcome text check (outcome ~ '^[a-z_]{1,30}$'),
  signs text[] not null default '{}',
  worrying boolean not null default false,
  unchecked boolean not null default false, -- a part of the call that no model read
  message text check (char_length(message) <= 300),
  steps jsonb not null default '[]', -- fixed names only: what it did, and why
  rings_until timestamptz,
  answered_at timestamptz,
  ended_at timestamptz,
  constraint guard_calls_once unique (call_id, user_id)
);
create index guard_calls_user_id_idx on public.guard_calls (user_id, created_at desc);
create index guard_calls_person_id_idx on public.guard_calls (person_id);
create index guard_calls_created_at_idx on public.guard_calls (created_at);

-- No policies on purpose: browsers never reach this table.
alter table public.guard_calls enable row level security;
revoke all on public.guard_calls from public, anon, authenticated;
grant select, insert, update, delete on public.guard_calls to service_role;

-- The user's yes, in their own row about somebody they are connected with: this person is told what the
-- guard did. It counts only while it isn't older than `consent_at`, as `texts_agreed_at` does, so ending
-- the connection ends it too.
alter table public.people add column guard_told_at timestamptz;

-- A message that a stranger left on the phone line, once it was looked at for fraud.
alter table public.other_calls
  add column warning text check (warning in ('fraud', 'unchecked'));
