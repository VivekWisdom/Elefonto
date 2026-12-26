-- One internet connection gets only a part of what all visitors share in a day. It is known by a
-- keyed fingerprint of its address, never by the address itself.
alter table public.users add column network text; -- where a visitor's space was opened. Cleared when they sign in
alter table public.usage add column network text; -- cleared by the daily clean-up once it is a day old

create index usage_network_idx on public.usage (created_at) where network is not null;
