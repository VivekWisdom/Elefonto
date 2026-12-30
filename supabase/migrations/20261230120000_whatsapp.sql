set lock_timeout = '5s';

-- A call through the app that makes their ordinary phone or their WhatsApp ring (docs/without-links.md,
-- docs/whatsapp.md). Off without DIAL=1 or WHATSAPP=1, and until then no row is ever written here.

-- One row for each such call: which way, how far it got, and when. Never a number. It goes with the call,
-- and with the clean-up once its length was counted.
create table public.dialled_calls (
  call_id uuid primary key references public.calls (id) on delete cascade,
  way text not null check (way in ('line', 'whatsapp')),
  -- Only for WhatsApp, where Meta tells our server and not the room. By phone it stays 'waiting'.
  state text not null default 'waiting'
    check (state in ('waiting', 'calling', 'ringing', 'picked_up', 'refused', 'over', 'failed')),
  -- WhatsApp's ID of the call has their number inside it. So here is only a keyed hash, to find the call
  -- again, and the ID itself locked with the user's key, to hang up.
  their_key text unique,
  their_nonce text,
  their_locked text,
  picked_up_at timestamptz,
  ai_left_at timestamptz,
  over_at timestamptz,
  created_at timestamptz not null default now(),
  constraint their_id_whole check ((their_nonce is null) = (their_locked is null))
);
create index dialled_calls_created_at_idx on public.dialled_calls (created_at);

-- What somebody answered in WhatsApp when it asked them whether we may ring them there. By the keyed
-- hash of their number and not by the person: so someone who said no, was deleted and is added again
-- isn't asked again.
create table public.whatsapp_permissions (
  user_id bigint not null references public.users (id) on delete cascade,
  phone_key text not null,
  state text not null default 'asked' check (state in ('asked', 'allowed', 'refused')),
  until timestamptz, -- of 'allowed'. Null: for ever
  asked_at timestamptz not null default now(),
  asked_before_at timestamptz, -- the time before that, because only two in a week are allowed
  ask_key text, -- a keyed hash of the message's ID, which has their number inside it too
  primary key (user_id, phone_key)
);
create index whatsapp_permissions_phone_key_idx on public.whatsapp_permissions (phone_key);
create index whatsapp_permissions_ask_key_idx on public.whatsapp_permissions (ask_key);

-- With the person, or another number, all of it goes but a refusal.
create function public.forget_whatsapp_permission()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  delete from public.whatsapp_permissions w
  where w.user_id = old.user_id and w.phone_key = old.phone_key and w.state <> 'refused';
  return null;
end;
$$;
revoke execute on function public.forget_whatsapp_permission() from public, anon, authenticated;
create trigger forget_whatsapp_permission_with_them
  after delete on public.people
  for each row
  when (old.phone_key is not null)
  execute function public.forget_whatsapp_permission();
create trigger forget_whatsapp_permission_with_number
  after update of phone_key on public.people
  for each row
  when (old.phone_key is not null and new.phone_key is distinct from old.phone_key)
  execute function public.forget_whatsapp_permission();

-- No policies on purpose: browsers never reach these tables.
alter table public.dialled_calls enable row level security;
alter table public.whatsapp_permissions enable row level security;
revoke all on public.dialled_calls, public.whatsapp_permissions from anon, authenticated;
grant select, insert, update, delete on public.dialled_calls, public.whatsapp_permissions to service_role;
