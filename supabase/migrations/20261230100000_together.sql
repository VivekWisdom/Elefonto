set lock_timeout = '5s';

-- The user presses Call, an ordinary phone rings, an AI asks whether they can talk, and puts them
-- through. Off without TOGETHER=1. Never a number, and nothing that was said.
create table public.together_calls (
  id uuid primary key,
  person_id bigint not null references public.people (id) on delete cascade,
  created_at timestamptz not null default now(),
  code text not null unique, -- names the room in which the user waits. Good for this one call
  to_phone boolean not null default false, -- the user's own phone rings instead
  rang_at timestamptz, -- the one ring
  attempt_id text, -- Sarvam's name for it
  answered_at timestamptz, -- the agent told us that somebody picked up
  told_agent_at timestamptz, -- the agent was told, once, to put them through
  talked_at timestamptz, -- the two were in the room together
  seen_at timestamptz, -- when the user's page last asked
  ended_at timestamptz,
  outcome text check (outcome in ('talked', 'message', 'no_answer', 'busy', 'failed', 'no_talk')),
  checked_at timestamptz -- when what they said to the AI was looked at for a stop and an emergency
);
create index together_calls_person on public.together_calls (person_id, created_at desc);
alter table public.together_calls enable row level security;
revoke all on public.together_calls from anon, authenticated;
grant select, insert, update, delete on public.together_calls to service_role;

-- The user's own number, for "talk on my phone". Locked with the user's own key.
alter table public.users
  add column own_phone_nonce text,
  add column own_phone_locked text,
  add constraint own_phone_whole check ((own_phone_nonce is null) = (own_phone_locked is null));
