set lock_timeout = '5s';

-- The AI translates a call between two languages until the user switches it off for that person, as
-- the owner asked on 28 December 2026. Only for people added from now on: whoever is there already
-- keeps what they have. The practice person is played by the user, so there it stays off.
alter table public.people alter column translate_calls set default true;
