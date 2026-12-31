-- An account that the owner of the app deactivated: it can read and delete, and reach nobody.
-- Empty: it is active. What it did and why stands nowhere, only in `admin_log` when it was changed.
alter table public.users add column deactivated_at timestamptz;
