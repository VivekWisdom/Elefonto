set lock_timeout = '5s';

-- For the AI ringing an ordinary phone, which stays off. While these two columns are missing, the
-- server takes it as off, whatever its settings say.

-- When they said yes to a message that spoke of it: that an AI may ring their ordinary phone, and that
-- the call is recorded. Every yes from before spoke only of a link, so nothing is filled in here. It
-- counts only while it isn't older than `consent_at`, as `texts_agreed_at` does.
alter table public.people add column phone_told_at timestamptz;

-- When we knew that nothing they said on that call was a stop we had missed. Null after an answered
-- call: nobody could check it, and no phone of theirs rings before they are asked again.
alter table public.phone_rings add column checked_at timestamptz;
