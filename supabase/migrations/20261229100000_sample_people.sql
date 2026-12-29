-- A filled space for the judges of a contest. Each of them gets their own.

-- Made up, to show the app. Nobody can ever ring, write to or invite them: see core/rules.py.
alter table public.people
  add column is_sample boolean not null default false,
  add constraint people_samples_never_agreed
    check (not is_sample or (consent_at is null and linked_user_id is null and phone_key is null));

-- Opened with the judges' name and password. It ends by itself, like any space without an account.
alter table public.users
  add column is_judge boolean not null default false;
