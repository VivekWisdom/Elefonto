-- The admin page: which account a phone line belongs to, features switched off for everyone, and
-- who changed what. Without these tables everything is as the server's own settings say.

create table public.service_settings (
  -- 'line:first' is the owner's own number. 'feature:chat' and so on are in `switches.py`.
  key text primary key check (key ~ '^(line|feature):[a-z_]{1,30}$'),
  is_on boolean, -- of a feature. It can only take away what the server allows
  -- Of a line. Null once that account is deleted: then the line belongs to nobody, and the page says so.
  user_id bigint references public.users (id) on delete set null,
  -- A call that began before this was answered for another account, so nothing of it may go to this one.
  changed_at timestamptz not null default now(),
  constraint a_line_or_a_feature check (
    case when key like 'line:%' then is_on is null else is_on is not null and user_id is null end
  )
);

-- Written before each change. Only the numbers of accounts, never a name or an email: so there is
-- nothing in it to delete when an account goes, and no foreign key that would change a line. A line
-- goes by itself after a year (`forget_old_changes`).
create table public.admin_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  by_user bigint not null,
  -- A key as above, or 'phone_access'. With 'failed:' before it, when that change didn't go through.
  what text not null check (char_length(what) between 1 and 50),
  about_user bigint, -- whose access it was
  old_value text check (char_length(old_value) <= 30),
  new_value text check (char_length(new_value) <= 30)
);

-- No policies on purpose: browsers never reach these tables.
alter table public.service_settings enable row level security;
alter table public.admin_log enable row level security;
revoke all on public.service_settings, public.admin_log from anon, authenticated, service_role;
grant select, insert, update, delete on public.service_settings to service_role;
-- Nobody edits it, our server neither. It can't choose the time of a line, so none can look old.
grant select on public.admin_log to service_role;
grant insert (by_user, what, about_user, old_value, new_value) on public.admin_log to service_role;

-- The only way that a line ever goes, for the daily clean-up. It takes no date, so that nobody can ask
-- for a younger one. It runs with the rights of its owner, because our server has none for this.
create function public.forget_old_changes()
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  gone integer;
begin
  delete from public.admin_log where at < now() - interval '1 year';
  get diagnostics gone = row_count;
  return gone;
end;
$$;
revoke execute on function public.forget_old_changes() from public, anon, authenticated;
grant execute on function public.forget_old_changes() to service_role;

-- Accounts by a part of their email. A function, because the filter of an ordinary request is in its
-- address, and addresses end up in logs. It gives only what the page shows. The exact one is first.
create function public.find_accounts(wanted text)
returns table (
  id bigint, name text, email text, created_at timestamptz, phone_access boolean, is_owner boolean
)
language sql
stable
set search_path = ''
as $$
  select u.id, u.name, u.email, u.created_at, u.phone_access, u.is_owner
  from public.users u
  where u.auth_user_id is not null and strpos(lower(u.email), lower(wanted)) > 0
  order by lower(u.email) = lower(wanted) desc, u.phone_access desc, u.created_at desc, u.id
  limit 50;
$$;
revoke execute on function public.find_accounts(text) from public, anon, authenticated;
grant execute on function public.find_accounts(text) to service_role;
