# Timed calls: plan

**Goal:** a user sets a day and a time, and the AI rings that person by itself, asks what the user approved, and sends a recap with a mood and, over several calls, what it noticed.

**Architecture:** a timed call is a row of its own, not a reminder, so "a reminder never calls anyone" stays true. The database's timer asks our server once a minute, and only if something is due. The server claims the row, checks every rule again and uses the one function that rings a phone today.

**Spec:** `docs/superpowers/specs/2026-12-30-scheduled-ai-calls-design.md`

## Global constraints

- Off without `TIMED_CALLS=1`, `TIMED_CALLS_AGENT_VERSION`, `TIMER_SECRET`, `WORDS_KEY` and everything that ringing out needs. A switch on `/admin`.
- Local branch only. No migration is run, no Sarvam credits, no change at Sarvam, no real call.
- `ring_out.place` keeps one caller.
- The number is locked with the user's key and gone from the row once nothing more is due: the database enforces it.
- Texts in all 11 languages, written by hand.

## Files

| File | What it does |
|---|---|
| `supabase/migrations/…_timed_calls.sql` | `timed_calls`, `timed_words`, `noticed`, `people.timed_told_at`, `phone_rings.timed_call`, the trigger for a stop, the timer |
| `core/timed_calls.py` | When the next one is, why not, the opening and the usual question in 11 languages, checks for a message |
| `stores/timed_calls.py` | Rows, the lock, claiming one that is due |
| `sarvam/timed_message.py` | Writes a message better, checks it, translates it back |
| `api/timed_calls.py` | The user's routes and the timer's |
| `api/ring_out.py` | `ring_once`: shared by a press and the timer |
| `timed_words.py`, `sarvam/noticed.py` | Keeps what was said, and what the AI noticed |
| `phone_line.py` | A mood for these calls |
| `web/app/(app)/people/[id]/timed-calls.tsx` and the reminder form | The form, the next call with Skip, what was noticed |

## Tasks

1. Migration and rules (`tests/test_timed_calls.py`): the next moment for once, daily and weekly over a change of clocks; every refusal; the opening says AI, whom for, recorded and written down, in 11 languages.
2. `ring_once` out of `ring_their_phone`: every existing test stays green.
3. Message: refused subjects, an unchecked one saves nothing, an approval fits only its text, person and language.
4. Routes and the timer: a second run rings nobody, late, talked today, skipped, stopped, the limit, a wrong secret.
5. After the call: mood, words, what was noticed, and what a refusal of each does.
6. Screens and texts, `/privacy`, `/open`, guide, `CLAUDE.md`, `voice-agents/ring-out.md`.

## Review focus

- The timer runs twice at once: one ring.
- The person says stop between two weekly calls: the number is gone, and nothing rings.
- The user talks to them an hour before: no ring that day, and next week's stays.
- The server was down for half an hour: no ring at an odd time, and the user is told.
- The number on the person's page changes: the old one is never rung.
