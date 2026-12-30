set lock_timeout = '5s';

-- A call at a set time that brings the user in: the AI asks whether they are free to talk, and one press
-- of the user's puts the two together. Off until the server's own settings switch it on. Nothing here
-- holds a number, a name or a word that was said.

-- When they said yes to a message which says that the AI may connect the two, and that the recording may
-- go on while they talk. No earlier yes is filled in. It counts only while it isn't older than
-- `consent_at`, as `phone_told_at` does.
alter table public.people add column connect_told_at timestamptz;

-- How the user comes in. Null: the AI talks to them, as before.
alter table public.timed_calls add column comes text check (comes in ('phone', 'page'));

-- One row is one ring, also when it brings the user in. All of it is null for every other ring.
alter table public.phone_rings
  add column comes text check (comes in ('phone', 'page')),
  add column code text unique check (code ~ '^[0-9]{15}$'), -- names the room, for this one call
  add column answered_at timestamptz,
  add column read_turns smallint, -- so many of their answers were read. Never what they were
  add column free_at timestamptz, -- they said that they can talk now
  add column free_turn smallint, -- with which of their answers
  add column noticed_at timestamptz, -- when the user was to be told of it
  add column join_pressed_at timestamptz,
  add column told_agent_at timestamptz, -- to connect the two. Once for each call
  add column blocked_at timestamptz, -- a stop or an emergency: from then on nobody is connected
  add column blocked_for text check (blocked_for in ('stop', 'help')),
  add column talked_at timestamptz,
  add column seen_at timestamptz, -- the page's last sign of life while they talk
  add column ended_at timestamptz,
  add column talked boolean, -- null: nobody has told us
  add column chat_id uuid references public.calls (id) on delete set null,
  add check (free_at is not null or (noticed_at is null and told_agent_at is null)),
  add check (blocked_at is null or told_agent_at is null or told_agent_at <= blocked_at),
  add check ((blocked_at is null) = (blocked_for is null)),
  add check (talked_at is null or told_agent_at is not null);
create index phone_rings_chat_id_idx on public.phone_rings (chat_id) where chat_id is not null;
