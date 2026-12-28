set lock_timeout = '5s';

-- One chat for each person, the rest of it: texts between two connected accounts, words that are
-- locked, and texts that stay until their owner deletes them.

-- A text from one account to another is two rows, one in each space, as a call between them is. So
-- nobody reads the other one's row, and deleting takes away one's own copy only. Written in one
-- statement, so there are both or none. Which of the two wrote it is all that isn't locked, with
-- the time.
create table public.direct_texts (
  id uuid primary key default gen_random_uuid(),
  person_id bigint not null references public.people (id) on delete cascade, -- whose space it is in
  text_id uuid not null, -- made by the page that sent it, so that sending it again changes nothing
  mine boolean not null, -- the owner of this row wrote it
  created_at timestamptz not null default now(),
  nonce text not null,
  ciphertext text not null, -- with the key of the owner of this row, in `word_keys`
  seen_at timestamptz, -- when the owner's own chat showed it, so that Today leaves it out
  constraint direct_texts_once unique (person_id, text_id, mine),
  -- What the user wrote never has it: that would tell them whether it was read.
  constraint direct_texts_seen_is_theirs check (seen_at is null or not mine)
);
create index direct_texts_person_id_idx on public.direct_texts (person_id, created_at desc);
create index direct_texts_unseen_idx on public.direct_texts (person_id, created_at desc)
  where not mine and seen_at is null;

-- No policies on purpose: browsers never reach this table.
alter table public.direct_texts enable row level security;
revoke all on public.direct_texts from public, anon, authenticated;
grant select, insert, update, delete on public.direct_texts to service_role;

-- Being connected isn't enough to write: many agreed to calls before there were texts. So each of
-- the two says yes to them once, in their own row. It counts only while it isn't older than the
-- connection itself (`consent_at`). And whether an invitation spoke of texts when it was made: then
-- whoever sent it has said yes with it.
alter table public.people add column texts_agreed_at timestamptz;
alter table public.account_invites add column tells_of_texts boolean not null default false;

-- What goes by a link is locked with the user's own key from now on: what they wrote with what the
-- voice says, and apart from that the answer with its translation. Rows from before, if there are
-- any, keep their plain columns and can still be read.
alter table public.messages
  alter column wrote drop not null,
  alter column says drop not null,
  add column nonce text,
  add column ciphertext text,
  add column answer_nonce text,
  add column answer_ciphertext text,
  add constraint messages_have_words
    check (ciphertext is not null or (wrote is not null and says is not null)),
  add constraint messages_locked_whole check (
    (nonce is null) = (ciphertext is null)
    and (answer_nonce is null) = (answer_ciphertext is null)
  ),
  -- The written line of a message in a voice stays in the chat without the voice, because texts
  -- stay until their owner deletes them. `approved` still says that it was one, and with no voice
  -- its link is over.
  drop constraint messages_heard_if_spoken,
  add constraint messages_heard_if_spoken check (voice_id is null or approved is not null),
  drop constraint messages_voice_id_fkey,
  add constraint messages_voice_id_fkey
    foreign key (voice_id) references public.voices (voice_id) on delete set null;

-- Recording a style again changes the voice in its row. As when a voice is deleted: the line stays,
-- and its link is over. The trigger `voice_changes` calls it.
create or replace function public.forget_messages_of_old_voice()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  update public.messages set voice_id = null where voice_id = old.voice_id;
  return new;
end;
$$;
revoke execute on function public.forget_messages_of_old_voice() from public, anon, authenticated;
