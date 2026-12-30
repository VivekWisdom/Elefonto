# A family call from a circle: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A family call starts from a circle's page, and a circle never holds more people than fit into a call.

**Architecture:** `family_calls` gets the number of its circle, at most one open call for each. The signed-in owner asks for the open call of a circle and gets its key, so every device can show it. The circle's page shows the same panel as `/people/family`.

**Tech Stack:** FastAPI, Supabase, Next.js 16. Nothing new.

**Spec:** `docs/superpowers/specs/2026-12-30-circle-calls-design.md`, approved by the owner on 30 December 2026.

## Global constraints

- You and up to 11 others, for a family, friends and a club. 11 is `family.GUESTS`, written once in the backend.
- Nobody is removed from a circle that is larger already, and its week plans go on.
- Nobody is rung. Nothing is kept of who was there. The host's key goes in a header, never in an address.
- Another account gets a 404 for the circle, the call and the key.
- With `FAMILY_CALL` or its switch on `/admin` off, no screen speaks of it.
- Texts by hand in 11 languages, without anyone's gender.

## Review focus

- Two devices press at the same moment: one call, and both get it.
- The last call of the circle is older than a day and its row is still there: a new one can begin.
- "Everyone" grew past 11 since it was saved: no call, but the plan works.
- The circle is deleted during a call: the talk goes on, and this browser can still end it.
- This browser also has a call open that isn't of a circle: neither forgets the other.

### Task 1: At most 11 others in a circle

**Files:** `core/week.py` (`MOST_FRIENDS` → `MOST_PEOPLE = family.GUESTS`), `api/circles.py` (`people_from`), tests beside the present ones for circles.

**Produces:** `week.MOST_PEOPLE: int`; `api.circles.is_too_large(circle: Circle, known: dict[int, Person]) -> bool`.

- [ ] Tests that fail first: for each kind 11 are saved and 12 get a 422 "Too many people"; a family without a list gets it too once there are 12 to choose from; a circle of 12 from before still lists 12 and still makes a plan, can't be saved with 12, and can with 11.
- [ ] Implement, run the tests of circles and weeks, commit.

### Task 2: One open call for each circle

**Files:** `supabase/migrations/20261230170000_circle_calls.sql`, `stores/family.py`, `api/family.py`, `tests/fake_db.py`, `tests/test_circle_calls.py`.

**Produces:**
- `family_calls.circle_id bigint null references circles (id) on delete set null`, with a unique index where it isn't null.
- `stores.family.add(host, host_name, secret, circle_id=None) -> FamilyCall | None` (None: somebody else was first), `stores.family.of_circle(user_id, circle_id) -> FamilyCall | None`.
- `POST /api/family` takes `circle_id: int | None`. `GET /api/family/circles/{circle_id}` answers `Started | null`.

- [ ] Tests that fail first: a call of a circle is found again by its owner with the same code and key; a second press gives the same call; another account gets a 404 for both routes; a circle that is too large gets a 409 "too_many"; one over a day old makes way; after the end there is none; a deleted circle ends no call; two at the same moment make one.
- [ ] Implement, run `test_family.py` and the new file, commit.

### Task 3: The browser remembers more than one

**Files:** `web/lib/family/kept.ts`, `kept.test.ts`, `web/app/family/family-screen.tsx`.

**Produces:** `Hosting.circle_id?: number`; `keepHosting(host)` puts a circle's call beside the other one; `hosting(now?, store?)` is still the one without a circle; `hostOf(code, now?, store?) -> Hosting | null`; `dropHosting(id, store?)`; `forgetFamilyCalls()` forgets all.

- [ ] Tests that fail first for each line above, then implement, and the page of the call uses `hostOf(code)`. Commit.

### Task 4: The circle's page

**Files:** Create `web/app/(app)/calendar/week/circle-call.tsx`, `web/components/family-call-panel.tsx` (`MakeCall`, `OpenCall`, taken out of `start-family-call.tsx`). Modify `week-screen.tsx`, `who-is-in.tsx`, `circle-form.tsx`, `lib/week.ts` (`MOST_PEOPLE = 11`), the words, `lib/circle-call.test.ts`.

**Words:** `circles.who` with 11, for every kind. `circles.tooMany`: "11 people at most, so that all of you fit into one call. Untick some first." `circles.call`: "Everyone together in one call. Nobody is rung: you send a link."

- [ ] Tests that fail first: without `can_family_call` nothing shows and nothing is asked; no call shows one button; making one sends `circle_id`; an open one shows who is there, on a browser that knew nothing of it; a circle of 12 says `tooMany` and leads to choosing; the form refuses 12 and a new family starts with nobody ticked if there are more than 11.
- [ ] Implement, `pnpm lint && pnpm test && pnpm build`, look at it at 360 and 1366 px, commit.

### Task 5: What the app says about it

**Files:** `guide` in the words, `features.json` (a new entry under its part, `family-call` as it is), `web/app/privacy` if a sentence is no longer true, `docs/plan.md`, `CLAUDE.md`, `PROGRESS.md`.

- [ ] Full tests in parallel parts. The migration on the test database. Push `develop`, then `staging`.
