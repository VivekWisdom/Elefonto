-- What the user writes about a group, for themselves. Never sent to a model.
alter table public.circles
  add column about text not null default '' check (char_length(about) <= 120);
