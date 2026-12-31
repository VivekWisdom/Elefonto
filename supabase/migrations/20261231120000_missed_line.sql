set lock_timeout = '5s';

-- The line "You missed their call." on a relative's phone: the last call it was shown for, so that each
-- call puts it there once (api/phone.py). No foreign key: the call may be deleted, and this is only a mark.
alter table public.app_devices add column missed_for uuid;
