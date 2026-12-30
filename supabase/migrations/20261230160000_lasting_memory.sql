set lock_timeout = '5s';

-- What the AI remembers of someone for longer than a few chats, as single lines. Each is a note of a recap
-- that the user already has, word for word, or what the user wrote in its place. Locked with their own key.
-- Off until the server's own settings switch it on (LASTING_MEMORY).

alter table public.people
  -- When they said yes to the message which says that the AI remembers. No earlier yes is filled in. It counts
  -- only while it isn't older than `consent_at`, as `timed_told_at` does.
  add column memory_told_at timestamptz,
  -- "Delete what it remembers about me". Theirs alone: the user can't change it, and isn't told.
  add column memory_refused_at timestamptz;

alter table public.memories
  add column looked_at timestamptz, -- when it was looked at for a lasting line
  add column left_out_at timestamptz; -- no longer true, or deleted there: the AI doesn't get it any more

create table public.lasting_notes (
  id uuid primary key,
  person_id bigint not null references public.people (id) on delete cascade,
  user_id bigint not null references public.users (id) on delete cascade,
  kind text not null check (kind in ('fact', 'plan')),
  by_user boolean not null default false, -- they put it right: no model may change it
  notes bigint[] not null default '{}', -- the notes it comes from, in `memories`
  heard_at timestamptz not null, -- when they last said so
  nonce text not null,
  ciphertext text not null
);
create index lasting_notes_person_id_idx on public.lasting_notes (person_id);
create index lasting_notes_user_id_idx on public.lasting_notes (user_id);

-- No policies on purpose: browsers never reach this table.
alter table public.lasting_notes enable row level security;
revoke all on public.lasting_notes from anon, authenticated;
grant select, insert, update, delete on public.lasting_notes to service_role;
