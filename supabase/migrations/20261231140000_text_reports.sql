set lock_timeout = '5s';

-- Someone reported a text that another account wrote to them. The admin sees both accounts, the
-- reason and the day, and the text only if it was sent along: then it stands here too, locked with the
-- key of whoever reported it, until the report is closed.
create table public.text_reports (
  id bigint generated always as identity primary key,
  by_user bigint not null references public.users (id) on delete cascade,
  about_user bigint not null references public.users (id) on delete cascade,
  -- Of the reporter's own copy in `direct_texts`, which they may delete: so it is no foreign key.
  text_id uuid not null,
  reason text not null check (reason in ('harassment', 'fraud', 'threat', 'other')),
  created_at timestamptz not null default now(),
  nonce text,
  ciphertext text,
  done_at timestamptz,
  -- A second report of the same text takes the place of the first.
  constraint text_reports_once unique (by_user, text_id),
  constraint text_reports_locked_whole check ((nonce is null) = (ciphertext is null)),
  constraint text_reports_closed_has_no_text check (done_at is null or ciphertext is null)
);
create index text_reports_about_user_idx on public.text_reports (about_user);
create index text_reports_open_idx on public.text_reports (created_at desc) where done_at is null;

-- No policies on purpose: browsers never reach this table.
alter table public.text_reports enable row level security;
revoke all on public.text_reports from public, anon, authenticated;
grant select, insert, update, delete on public.text_reports to service_role;
