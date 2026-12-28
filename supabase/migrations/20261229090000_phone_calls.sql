set lock_timeout = '5s';

-- A call through the app to an ordinary phone, in place of a link. Off without DIAL=1, and until then
-- no row has this kind. Never a number: only that this person's phone was rung.
alter table public.calls
  drop constraint calls_kind_check,
  add constraint calls_kind_check check (kind in ('jumbo', 'direct', 'phone'));
