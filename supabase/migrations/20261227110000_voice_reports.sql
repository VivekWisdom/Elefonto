-- Someone who got a call can report that the voice in it was copied without permission. The copy is
-- deleted at once. How often that happened decides whether the account may copy a voice again.
alter table public.users
  add column voice_reports integer not null default 0,
  add column voice_reported_at timestamptz;

alter table public.calls add column voice_reported_at timestamptz; -- each call counts once
