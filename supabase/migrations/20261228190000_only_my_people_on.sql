set lock_timeout = '5s';

-- "Only my people" is on until the user switches it off, as the owner asked on 28 December 2026. It
-- counts only for an account that a phone line of its own is linked to, so nobody else notices. From
-- then on a caller whom that account hasn't saved can't leave a message.
alter table public.users alter column only_my_people set default true;
update public.users set only_my_people = true where not only_my_people;
