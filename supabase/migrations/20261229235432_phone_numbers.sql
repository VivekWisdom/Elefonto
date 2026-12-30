set lock_timeout = '5s';

-- The number of someone whose phone the AI may ring for this user, so that it is typed only once. The
-- user asked for that. Locked with the user's own key, and only where the server's settings allow such
-- calls. Everyone else's number stays a scrambled form and four digits.
alter table public.people
  add column phone_nonce text,
  add column phone_locked text,
  add constraint phone_locked_whole check (
    (phone_nonce is null) = (phone_locked is null) and (phone_locked is null or phone_key is not null)
  );

-- "Stop calling me" and another number take it away in the same write, whichever part of the app it
-- came from. So no number outlives a stop.
create function public.forget_phone_number()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.stopped_at is not null
    or (new.phone_key is distinct from old.phone_key and new.phone_locked is not distinct from old.phone_locked)
  then
    new.phone_nonce := null;
    new.phone_locked := null;
  end if;
  return new;
end;
$$;
revoke execute on function public.forget_phone_number() from public, anon, authenticated;
create trigger forget_phone_number
  before update of stopped_at, phone_key, phone_locked on public.people
  for each row
  when (new.phone_locked is not null)
  execute function public.forget_phone_number();
