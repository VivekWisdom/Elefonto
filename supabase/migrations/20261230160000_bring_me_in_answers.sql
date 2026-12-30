set lock_timeout = '5s';

-- A call at a set time that brings the user in. Sarvam gives a tool neither the words of the call nor its
-- length while it goes on, so the agent sends one answer at a time and our server counts them itself.
-- Nothing here holds a word that was said. `read_turns` stays: so many of them a model has read.
alter table public.phone_rings
  add column answers smallint, -- so many answers of theirs came
  add column other_at timestamptz; -- somebody else, or a child, has the phone. Null once they came to it
