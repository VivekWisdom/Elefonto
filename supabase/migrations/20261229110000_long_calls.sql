set lock_timeout = '5s';

-- The long-call alert: someone's own phone notices that they have been on a call for long with a
-- number they haven't saved, and people they chose are told. Never who, a number, which app, or a
-- word. The server hears of a call only once it is long.

-- Switched on, on one phone of this account. Signing out there takes it away.
create table public.long_call_watches (
  user_id bigint primary key references public.users (id) on delete cascade,
  session_key text not null references public.sessions (key) on delete cascade,
  key_hash text not null unique check (key_hash ~ '^[0-9a-f]{64}$'), -- what that phone shows us
  created_at timestamptz not null default now()
);
create index long_call_watches_session_key_idx on public.long_call_watches (session_key);

-- Whom they chose, in their own rows. It counts only while it isn't older than the connection
-- itself (`people.consent_at`), so ending that ends this too.
create table public.long_call_people (
  person_id bigint primary key references public.people (id) on delete cascade,
  chosen_at timestamptz not null default now()
);

-- One row for each long call, for a day.
create table public.long_calls (
  id uuid primary key, -- made up by the phone, so that telling us twice changes nothing
  user_id bigint not null references public.users (id) on delete cascade,
  started_at timestamptz not null,
  created_at timestamptz not null default now(),
  heard_at timestamptz not null default now(), -- the last time that the phone said it goes on
  again_at timestamptz, -- when they were told a second time. There is no third
  ended_at timestamptz,
  fine_at timestamptz -- "I'm fine"
);
create index long_calls_user_id_idx on public.long_calls (user_id, created_at desc);
create index long_calls_created_at_idx on public.long_calls (created_at);

-- Who was told of it: that one's own row about the person who is on the call.
create table public.long_calls_told (
  call_id uuid not null references public.long_calls (id) on delete cascade,
  person_id bigint not null references public.people (id) on delete cascade,
  primary key (call_id, person_id)
);
create index long_calls_told_person_id_idx on public.long_calls_told (person_id);

-- No policies on purpose: browsers never reach these tables.
alter table public.long_call_watches enable row level security;
alter table public.long_call_people enable row level security;
alter table public.long_calls enable row level security;
alter table public.long_calls_told enable row level security;
revoke all on public.long_call_watches, public.long_call_people, public.long_calls,
  public.long_calls_told from public, anon, authenticated;
grant select, insert, update, delete on public.long_call_watches, public.long_call_people,
  public.long_calls, public.long_calls_told to service_role;
