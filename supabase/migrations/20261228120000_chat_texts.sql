-- One chat for each person: the user can write to someone too. A text is a message that no voice
-- speaks, so it has no voice, and nobody had to hear it first. All else is as for a message in a
-- voice: the link, its code, the answers, and the 30 days until the daily clean-up.
alter table public.messages
  alter column voice_id drop not null,
  alter column approved drop not null,
  add constraint messages_heard_if_spoken check ((voice_id is null) = (approved is null)),
  -- Every try to answer, also one that couldn't be checked and doesn't count in `answers`.
  add column tries smallint not null default 0,
  -- When they last seemed to need help. A later answer doesn't change it.
  add column urgent_at timestamptz;
update public.messages set tries = answers;
update public.messages set urgent_at = answered_at where urgent;
