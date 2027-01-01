# What the live site needs for calls to ordinary phones

Written on 1 January 2027 from the code: what `staging` has and `main` hasn't. **Nothing of this is done, and nothing goes to live before the owner says so.** Each part needs its own yes. Values of settings never stand here.

`main` is 306 commits behind, so it can't be only these calls: everything since 29 December goes along, switched off where it has a setting.

## The order

| | Step | Who | Can it be undone? |
|---|---|---|---|
| 1 | A backup of the live database | Owner, in Supabase | |
| 2 | The 19 migrations below, in their order | Claude, after a yes | They add tables, columns and functions and widen a few checks, so the code that is online now should go on working. That wasn't tried |
| 3 | The voice worker, then the website, with every new setting empty | Claude, after a yes | Yes: the version before, at LiveKit and Vercel |
| 4 | Look: front page, setup, a practice call, a call by link, the stop, an alert. Nothing new may show | Both | |
| 5 | The agent at Sarvam, the entrance and the webhook at LiveKit | Both | Yes |
| 6 | The settings, `TOGETHER=1` last, and deploy the website again | Owner types them | Yes: the switch on `/admin` counts within seconds |
| 7 | One call to the owner's own phone | Owner | |
| 8 | Name accounts on `/admin`, one by one | Owner | Yes, in the same place |

## The migrations

All of `supabase/migrations` from `20261229080000_family_calls.sql` to `20261231140000_text_reports.sql` that the live database doesn't have: family calls, phone calls, long calls, scam guard, timed calls, phone numbers, together, missed calls, WhatsApp, phone money, bring me in (two), circle calls, lasting memory, unused spaces, locked notes, missed line, deactivated, text reports. They ran on the test database in this order.

- **All of them are needed,** also for what stays off: the new code reads their columns.
- `timed_calls` starts a timer in the database that runs every minute. Without `timer_url` and `timer_secret` in Supabase's vault it does nothing.
- `unused_spaces` and the others fill in nothing for accounts that are there. Whoever reads the files again before the day should look for that.
- First `supabase db push --dry-run`, and the list has to be exactly these.

## The settings for the calls

On Vercel, for Production. What is there already: the phone line and `RING_OUT` with its seven.

| Setting | What it is |
|---|---|
| `TOGETHER_AGENT_VERSION` | The version of the live agent that asks and puts through ([together.md](../voice-agents/together.md)) |
| `TOGETHER_SIP` | The address of the live project's phone bridge |
| `TOGETHER` | `1`, last |
| `TIMED_CALLS_AGENT_VERSION`, `TIMER_SECRET`, `TIMED_CALLS` | Only for calls at a set time. And the two secrets in the vault |
| `BRING_ME_IN_AGENT_VERSION`, `BRING_ME_IN_PAGE_AGENT_VERSION`, `BRING_ME_IN` | Only for set-time calls that bring the user in |

`WORDS_KEY` is there and must stay as it is. The worker needs no new setting for these calls. Everything else new stays empty at first: `FAMILY_CALL`, `GUARD`, `QUICK_REPLIES`, `FREE_NOTICE`, `LASTING_MEMORY`, `LOCK_NOTES`, `UNUSED_SPACES`, `LONG_CALLS`, `PHONE_MONEY`, `MISSED_CALLS`, `WHATSAPP`, `DIAL`.

Without `PHONE_MONEY` nobody has a limit in minutes, only three calls a day to each phone and `TOGETHER_A_DAY` for everyone together (100). So name few accounts, and keep an eye on the costs on `/admin`.

## At Sarvam

The live agent, "Elefonto rings", gets the new versions as they were tried on "Elefonto rings staging", with two differences: its tools go to `https://www.elefonto.com`, and they use the live secret. Then a text chat for each: yes, not now, "who is this?", and a stop.

## At LiveKit, in the live project

- The entrance, with `scripts/phone_bridge.py make` and the addresses that Vobiz lists on that day. Then a try from another address has to be refused.
- The webhook to `https://www.elefonto.com/api/livekit`. Without it nobody notices a page that crashed while two people talk.

## What people read

The privacy page, the terms and the guide go online with the website in step 3. Before it, read in them what they say about calls to ordinary phones, at set times and on WhatsApp, and that nothing there promises what is still off.

## The Android app

The link on the live site (version 0.4.4) ends on **11 January 2027**, whether the rest goes live or not. The sound that the owner tried on 31 December is only in 0.5.1, which opens the test site. So the live site needs a build of its own, and then its address in `android` of `app.config.json`.

## Before the owner says yes

- The tests under "Still to try" on `/admin/features` of the test site are through.
- One family that agreed used it for a week, and `scripts/phone_week.py` shows what came of it.
