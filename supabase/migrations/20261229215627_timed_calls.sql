set lock_timeout = '5s';

-- Calls that the AI makes by itself at a time the user set. Off until the server's own settings switch
-- them on. The words of such a call, and what the AI noticed over several, are tables of their own:
-- nothing here touches `saved_words`, which no AI reads.

-- When they said yes to the message that speaks of all of this: calls at set times, the recording,
-- what is written down and read by the AI, and how they are. No earlier yes is filled in. It counts only
-- while it isn't older than `consent_at`, as `phone_told_at` does.
alter table public.people add column timed_told_at timestamptz;

create table public.timed_calls (
  id uuid primary key,
  person_id bigint not null references public.people (id) on delete cascade,
  on_date date not null, -- on the user's calendar; the first day, when it repeats
  at_time time not null,
  timezone text not null, -- the user's
  repeat text check (repeat in ('daily', 'weekly')), -- null: once
  tell_before smallint check (tell_before in (5, 15, 30, 60)), -- minutes. Null: no notice
  next_at timestamptz, -- null: nothing more is due
  tell_at timestamptz, -- when the notice is due. Null: sent, or none wanted
  result text check (
    result in ('ringing', 'connected', 'no_answer', 'busy', 'failed', 'talked', 'skipped', 'late', 'not_rung')
  ),
  result_at timestamptz,
  -- The number and what is said, locked with the user's own key.
  nonce text,
  ciphertext text,
  created_at timestamptz not null default now(),
  -- Once nothing is due, the number is gone.
  check ((next_at is null) = (nonce is null) and (next_at is null) = (ciphertext is null)),
  check (next_at is not null or tell_at is null)
);
create index timed_calls_person_id_idx on public.timed_calls (person_id);
create index timed_calls_next_at_idx on public.timed_calls (next_at) where next_at is not null;
create index timed_calls_tell_at_idx on public.timed_calls (tell_at) where tell_at is not null;

-- Which ring came from the timer. Null for a press.
alter table public.phone_rings
  add column timed_call uuid references public.timed_calls (id) on delete set null;
create index phone_rings_timed_call_idx on public.phone_rings (timed_call) where timed_call is not null;

-- What was said on such a call, without what they asked to keep private.
create table public.timed_words (
  call_id uuid primary key references public.calls (id) on delete cascade,
  user_id bigint not null references public.users (id) on delete cascade,
  person_id bigint not null references public.people (id) on delete cascade,
  made_at timestamptz not null,
  nonce text not null,
  ciphertext text not null
);
create index timed_words_user_id_idx on public.timed_words (user_id);
create index timed_words_person_id_idx on public.timed_words (person_id, made_at desc);

-- What the AI noticed over several of them. Written anew after each call.
create table public.noticed (
  person_id bigint primary key references public.people (id) on delete cascade,
  user_id bigint not null references public.users (id) on delete cascade,
  made_at timestamptz not null,
  nonce text not null,
  ciphertext text not null
);
create index noticed_user_id_idx on public.noticed (user_id);

-- No policies on purpose: browsers never reach these tables.
alter table public.timed_calls enable row level security;
alter table public.timed_words enable row level security;
alter table public.noticed enable row level security;
revoke all on public.timed_calls, public.timed_words, public.noticed from anon, authenticated;
grant select, insert, update, delete
  on public.timed_calls, public.timed_words, public.noticed to service_role;

-- "Stop calling me" and a changed number end every timed call, in the same write, whichever part of the
-- app it came from. So no number outlives a stop.
create function public.end_timed_calls()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  update public.timed_calls
  set next_at = null, tell_at = null, nonce = null, ciphertext = null
  where person_id = new.id and next_at is not null;
  return null;
end;
$$;
revoke execute on function public.end_timed_calls() from public, anon, authenticated;
create trigger end_timed_calls
  after update of stopped_at, phone_key on public.people
  for each row
  when (
    (new.stopped_at is not null and old.stopped_at is null)
    or new.phone_key is distinct from old.phone_key
  )
  execute function public.end_timed_calls();

-- The timer. Once a minute it looks for something due, and only then asks our server. Where that is, and
-- the secret, are in the vault as `timer_url` and `timer_secret`, never in here. Without them nothing
-- happens. The server decides everything else, and each of its steps counts once.
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

create function public.ask_about_timed_calls()
returns void
language plpgsql
set search_path = ''
as $$
declare
  address text;
  secret text;
begin
  if not exists (
    select 1 from public.timed_calls where next_at <= now() or tell_at <= now()
  ) then
    return;
  end if;
  select decrypted_secret into address from vault.decrypted_secrets where name = 'timer_url';
  select decrypted_secret into secret from vault.decrypted_secrets where name = 'timer_secret';
  if address is null or secret is null then
    return;
  end if;
  perform net.http_post(
    url := address,
    headers := jsonb_build_object('Authorization', 'Bearer ' || secret),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
end;
$$;
revoke execute on function public.ask_about_timed_calls() from public, anon, authenticated, service_role;

select cron.schedule('timed-calls', '* * * * *', 'select public.ask_about_timed_calls()');
-- The extension notes every run and never clears its notes.
select cron.schedule(
  'timed-calls-notes', '17 3 * * *',
  $$delete from cron.job_run_details where end_time < now() - interval '3 days'$$
);
