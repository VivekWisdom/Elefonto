set lock_timeout = '5s';

-- A family call can belong to a circle, so that the circle's page shows it on every device of its
-- owner. One open call for each circle: two presses at once make one. Calls without a circle stay as
-- they are, and a circle that is deleted ends no call.
alter table public.family_calls
  add column circle_id bigint references public.circles (id) on delete set null;
create unique index family_calls_circle_id_key on public.family_calls (circle_id);
