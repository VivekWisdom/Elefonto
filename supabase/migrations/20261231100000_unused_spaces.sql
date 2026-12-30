set lock_timeout = '5s';

-- Spaces with an account that nobody opens any more (core/unused.py). Off until the server's own setting
-- switches it on (UNUSED_SPACES), and nobody is meant before the app has told them.

alter table public.users
  -- The day on which the app told them. No earlier day is filled in: until then their space stays, as we
  -- promised.
  add column unused_told_on date,
  add column unused_reminded smallint not null default 0 check (unused_reminded between 0 and 2),
  add column unused_reminded_on date,
  add constraint users_unused_both_or_neither check ((unused_reminded = 0) = (unused_reminded_on is null));

-- As before, and whoever comes back starts anew.
create or replace function public.used_today(who bigint)
returns void
language sql
set search_path = ''
as $$
  update public.users
  set last_used_on = public.day_in_india(), unused_reminded = 0, unused_reminded_on = null
  where id = who and (last_used_on is distinct from public.day_in_india() or unused_reminded > 0);
$$;
revoke execute on function public.used_today(bigint) from public, anon, authenticated;
grant execute on function public.used_today(bigint) to service_role;
