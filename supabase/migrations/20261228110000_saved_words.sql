-- The words of a chat with the AI, for a user who switched that on. Never sound, and never a call
-- between two people. Each row is locked with the user's own key, and that key with one that only
-- the service has (WORDS_KEY). What somebody asked to keep private is left out before it gets here.

alter table public.users
  add column keep_words text check (keep_words in ('30_days', 'year', 'until_deleted')), -- null: off
  add column keep_words_since timestamptz; -- no chat from before is written down

-- Decisions of the person who was called. The user can't change or see them.
alter table public.people
  add column words_refused_at timestamptz, -- "don't write it down"
  add column words_deleted_at timestamptz; -- they had it deleted, also a chat still being saved

create table public.word_keys (
  user_id bigint primary key references public.users (id) on delete cascade,
  nonce text not null,
  wrapped text not null
);

create table public.saved_words (
  call_id uuid primary key references public.calls (id) on delete cascade,
  user_id bigint not null references public.users (id) on delete cascade,
  person_id bigint not null references public.people (id) on delete cascade,
  answers integer not null, -- which time the link was answered. Only the newest counts
  made_at timestamptz not null, -- when the call was
  delete_at timestamptz, -- null: until somebody deletes it
  nonce text not null,
  ciphertext text not null
);
create index saved_words_user_id_idx on public.saved_words (user_id, made_at);
create index saved_words_person_id_idx on public.saved_words (person_id, made_at desc);
create index saved_words_delete_at_idx on public.saved_words (delete_at) where delete_at is not null;

-- No policies on purpose: browsers never reach these tables.
alter table public.word_keys enable row level security;
alter table public.saved_words enable row level security;
revoke all on public.word_keys, public.saved_words from anon, authenticated;
grant select, insert, update, delete on public.word_keys, public.saved_words to service_role;

-- A link can be answered again. What an earlier round left goes as soon as the next one ends, and
-- here if that failed. Until then nobody can read it.
create function public.forget_old_rounds()
returns integer
language plpgsql
set search_path = ''
as $$
declare
  gone integer;
begin
  delete from public.saved_words as words using public.calls
  where calls.id = words.call_id and calls.answers <> words.answers;
  get diagnostics gone = row_count;
  return gone;
end;
$$;
revoke execute on function public.forget_old_rounds() from public, anon, authenticated;
grant execute on function public.forget_old_rounds() to service_role;

-- The user's choice, and with it a shorter time for what is already saved. Never a longer one: that
-- counts for new chats only. In one step, so that the two can't differ.
create function public.choose_words(owner bigint, choice text)
returns boolean
language plpgsql
set search_path = ''
as $$
declare
  there boolean;
begin
  update public.users set
    keep_words_since = case
      when choice is null then null
      when keep_words is null then now()
      else keep_words_since
    end,
    keep_words = choice
  where id = owner;
  there := found;
  if choice in ('30_days', 'year') then
    -- `least` leaves out a null, so what had no end gets one.
    update public.saved_words set delete_at = least(
      delete_at,
      made_at + case choice when '30_days' then interval '30 days' else interval '365 days' end
    )
    where user_id = owner;
  end if;
  return there;
end;
$$;
revoke execute on function public.choose_words(bigint, text) from public, anon, authenticated;
grant execute on function public.choose_words(bigint, text) to service_role;
