set lock_timeout = '5s';

-- One call for a whole family, each in their own language. Off without FAMILY_CALL=1, and until then
-- nothing reads this table. A row says which link leads to which call, for a day at most: it goes when
-- the host ends the call, or with the daily clean-up. Never who was in it, a language or a word.
create table public.family_calls (
  id uuid primary key,
  user_id bigint not null references public.users (id) on delete cascade, -- the host
  host_name text not null check (char_length(host_name) between 1 and 40),
  code_key text not null unique, -- a keyed hash of the code in the link, never the code
  links integer not null default 0, -- how often there was a new link: one each time someone is taken out
  -- Who was taken out, by the random name we gave them in the room. They stay out.
  taken_out text[] not null default '{}',
  ai_since timestamptz, -- when the AI was sent for, so that two who come in at once can't bring two
  created_at timestamptz not null default now()
);
create index family_calls_user_id_idx on public.family_calls (user_id);
create index family_calls_created_at_idx on public.family_calls (created_at);

-- No policies on purpose: browsers never reach this table.
alter table public.family_calls enable row level security;
revoke all on public.family_calls from anon, authenticated;
grant select, insert, update, delete on public.family_calls to service_role;
