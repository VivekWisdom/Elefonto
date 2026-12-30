set lock_timeout = '5s';

-- Notes, moods, what the user keeps, and what was made from them, locked with the key of their owner in
-- `word_keys`. A locked row has nothing in its plain columns. Rows from before stay as they are until
-- `scripts/lock_notes.py` has run, and can be read all along. Off until LOCK_NOTES is set.

alter table public.memories
  add column nonce text,
  add column ciphertext text; -- `text`

alter table public.calls
  add column recap_nonce text,
  add column recap_ciphertext text, -- the mood with its reason, and the question
  add column translations_nonce text,
  add column translations_ciphertext text;

alter table public.moments
  add column nonce text,
  add column ciphertext text, -- `text`
  add column jumbo_nonce text,
  add column jumbo_ciphertext text, -- `for_jumbo`. Both are null: the AI gets nothing
  drop constraint moments_text_check,
  add constraint moments_text_check check (
    case
      when ciphertext is not null then text = ''
      else char_length(text) between 1 and case when is_letter then 4000 else 400 end
    end
  );

alter table public.asks
  add column nonce text,
  add column ciphertext text, -- `english` and `texts`
  drop constraint asks_english_check,
  add constraint asks_english_check check (
    case when ciphertext is not null then english = '' else char_length(english) between 1 and 200 end
  );

alter table public.months
  add column nonce text,
  add column ciphertext text; -- `title`

alter table public.other_calls
  add column nonce text,
  add column ciphertext text; -- `notes`
