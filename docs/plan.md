# Plan

Status, 28 December 2026: M0 to M5, M7 to M12, M16 to M19, M21 to M23, M29, and the web and server parts of M27, M30, M31 and M33 are online at https://www.elefonto.com. The rest of M27, M31 and M32 is online since the night of 27 December, partly switched off. M34 to M40 are online since 28 December, except step 4 of M40. `PROGRESS.md` says what was tested and how. The order is under "Order". Docs checked the same day.

## Transport

**LiveKit Cloud rooms, with LiveKit Agents in place of Pipecat.**

- Pipecat's own WebRTC transport is peer-to-peer: one browser to one bot. A third person can't join, so it can't do Ending A.
- Daily and LiveKit both have real rooms. LiveKit also hosts the voice worker, in Mumbai (`ap-south`), on its free plan. With Daily, or with Pipecat on LiveKit, the worker needs a separate paid host, because Vercel is not suited to a process that stays connected for a whole call.
- Sarvam maintains a LiveKit guide covering Saaras v4, 105B and Bulbul v4 Flash.
- Ending A is clean: the worker leaves the room and its process ends the session, so it cannot hear anything. The two people stay connected.
- Cost of this choice: it departs from the brief's Pipecat suggestion, and Sarvam's most detailed latency guide is written for Pipecat.

## Shape

```
web (Next.js, Vercel) --> api (FastAPI, Vercel) --> Supabase
        |                                              ^
        +--> LiveKit room <-- worker (LiveKit Cloud, Mumbai) --> Sarvam
```

- **The opening is rendered before the call**, not during it. The text is fixed, so we generate it once per person with Sarvam's quality check on (streaming skips that check) and store it privately. No cloning delay on the call, and if cloning fails we already know to use the Bulbul wording.
- **Sarvam's latest TTS model**, if our account gets access, voices lines prepared ahead of the call, such as the companion's introduction and goodbye. The live chat stays on Bulbul v4 Flash.
- **Rules live in one Python package** used by both the API and the worker: consent, stop, calling hours, disclosure, private items, mood. One implementation, one test suite.
- **The state machine is plain Python** with no network calls, so scripted conversations can test it directly.

## Measured on 25 December

| What | Result |
|---|---|
| Cloned voice, time to first audio | 0.93 s over HTTP, 0.85 s over WebSocket. Neither matters on a call, because the opening is rendered beforehand. |
| Delay the caller hears before a reply | **1.41 s** median, 1.43 s slowest (one call, four replies, synthetic caller) |
| Same, before tuning | 1.95 s |

Most of the delay is Saaras deciding that someone has finished. It waits 1000 ms by default; we use 500 ms. It can go lower, but would cut off people who pause mid-sentence.

### Quick replies (28 December, off without `QUICK_REPLIES=1`)

One silence for everyone is slow for those who have finished, and too short for those who are looking for a word. So the silence and the wait are two things now:

1. Saaras hands over the words after 0.25 s of silence. Prism, 105B and Bulbul begin at once, side by side.
2. Prism says how likely it is that the sentence breaks off (`unfinished`) and that more is coming (`more`, a new question). The turn is over after 0.9 s of silence if they have clearly finished, 1.2 s if we aren't sure or they only said one word, 1.5 s if more is likely, 2.45 s if the sentence breaks off.
3. If they go on before that, nobody hears the prepared reply. What they say next belongs to the same turn, and is read whole.

A reply is heard only after Prism has read the whole turn. A stop or an emergency still needs half a second of silence, as before, and what follows such a pause is also read alone. Anyone with "wait longer" or "speak slower", and everyone of 60 and over, keeps the old waits. So does someone whom a quick reply has cut off twice. The waits before fixed lines stay as they were.

**What was measured.** Whole calls on one computer with the real worker and LiveKit, a made-up person with Bulbul's voice, and pauses of 0.5 to 1.5 seconds put in by hand. Prism's answers were real. Saaras's live connection couldn't be reached there, so its words came after a fixed time, and the times of the models are set so that the old waits give the 1.41 s measured above:

| | Before | Quick |
|---|---|---|
| Reply to someone who doesn't pause, Hindi | 1.41 s median, 1.52 slowest | **1.22 s**, 1.59 slowest |
| The same, English | 1.43 s, 1.46 slowest | **1.17 s**, 1.20 slowest, until the AI has cut in twice (8 replies); then 1.43 s |
| Cut off, Hindi (100 pauses) | 28 | **14** |
| Cut off, English | 32 of 100 pauses | **16 of 84** (stopped early) |
| Of these, at pauses up to 1.1 s | 1 of 120 | 2 of 116 |
| With Sarvam's real speed from that computer, 0.39 s away for each request, Hindi, 12 replies | 1.94 s, 2.64 slowest | **1.58 s**, 1.63 slowest |
| From "yes" to the next fixed line | 1.0 s | 1.0 s |

`scripts/eval_pauses.py` works the same out from Prism's answers alone, in all 11 languages (141 pauses): median 1.41 s before and 1.15 s now. Nobody is cut off more often up to a pause of 1.1 s, 1% instead of 0% at 1.3 s, and 26% instead of 48% at 1.5 s. Longer pauses are as before. Eight of the languages were only checked, not used for setting the thresholds.

**Not proven:** the same on a real call. It needs one with Saaras's live connection, before and after, with someone who takes their time.

Two smaller gains came with it. Bulbul's first 50 to 80 ms are silence, which quick replies leave out. And live translation, with or without the setting, now plays a sentence as soon as its sound begins: from this computer that was after 0.42 to 0.49 s instead of 0.58 to 1.20 s.

## Memory and recap (M3)

1. During the companion chat, what is said stays in the worker's memory only.
2. The chat ends with one short goodbye. What they asked to keep private, also over the goodbye, is left out of the recap. If they asked it of everything, there are no notes and no mood.
3. After it has left the room, 105B writes short notes and names what was asked to be kept private.
4. Prism checks each note: is it private, did they really say it, what feeling does it show. If someone asked for privacy and we can't tell about what, nothing is shared.
5. The mood reason is made of shared notes, never written by a model. The suggested question is written from shared notes only, and Prism checks that it doesn't invent anything.
6. A note that only repeats an earlier one is dropped. The AI brings up earlier chats, so old news can otherwise look as if it was said again.
7. The next call starts from the saved notes, with how long ago each was said.

This departs from the brief in one way: private items are not stored with a flag. They are not stored at all, so nothing can leak later. The cost is that the AI forgets them too.

## The app around the call (M4)

- **Today** suggests one person at most. The order is: an emergency in the last day, low on the last two calls, a better time they gave, a chat with the companion that the user hasn't followed up, then overdue. Once the two have talked, earlier calls no longer count.
- **People** holds details, consent and past recaps. The user can't set what belongs to the person: consent needs a ticked box and is refused after a stop, and a mood note the person refused stays off.
- **My voice** needs a ticked box and a text read aloud, with three new words each time. Saaras writes it down, code compares it, and Prism checks that it means yes. The copy is made from that recording, because Sarvam has no speaker check that we found. Only the time is kept. Whoever got a call can report the copy, which deletes it.

### Opening styles

The clone copies the mood of its recording, and cloning has no emotion setting we can rely on. So each style (warm, neutral, happy, expressive, sad) is its own recording, its own saved voice and its own fixed wording. If the chosen style isn't recorded, another recorded voice speaks with its own wording. Every wording says it is an AI right after the greeting and ends on the same question, because Prism reads the answer to it.

## Visitors (M5)

- **A space per browser.** "Try it" sets an httpOnly cookie holding a random key. The database stores only its hash. Without the cookie the API shows nothing, so someone who opens a call link sees no recaps.
- **The owner** is whoever runs it locally (`LOCAL_OWNER=1`, set by `scripts/dev.sh`), or whoever opens the public site with `OWNER_CODE`.
- **Spaces last three days.** They are cleared when a new visitor arrives and by a daily timer, 300 at a time. Those with something at Sarvam, such as a cloned voice, go one by one, with that deleted first.
- **Limits** are in `core/limits.py`: 10 calls a day each and 100 for everyone, 5-minute chats, 4 calls with the AI at once. A call counts when it is answered, because that is when the AI starts. The owner has no daily limit.
- **Kept for families:** people who only try the app get at most 60 of these 100 calls and 2 of the 4 places, and the same part of what else is shared in a day. The rest is for signed-in people who call someone real. `TRIAL_PERCENT_OF_DAY` and `TRIAL_PERCENT_OF_PLACES` change it. What stays possible: anyone can have several Google accounts, and each of them has ten calls a day, so four of them can use up the 40.
- **A practice call is only for the user.** Its link works in the browser that has their space, or for a minute and once in the browser that the phone app opens. Anyone else sees the way to the recorded call. So the AI can't be sent to someone who never agreed.
- **New spaces** are limited only so that the database can't fill up: 25,000 a day, and 1,000 from one address (for IPv6, one /48). Signing in with Google always works. `VISITORS_A_DAY` changes it.
- **Places for the AI** (`api/places.py`): the server opens the room, looks which rooms came first, and sends for the AI only if it has a place. Two people talking without the AI take none. `AI_CALLS_AT_ONCE` changes how many there are.
- **A made-up Mammi** can answer a practice call (`PRACTICE_ACTOR=0` or the admin page switches her off), so that nobody needs a second browser. She is played by the AI inside the same worker job and says so to the visitor first. The call counts towards the same limits and takes one place until she has hung up: about a minute and a half if the visitor doesn't join, and up to about four when they do.
- **Sample chats** are made up and labelled. The AI can use them, so even a first call shows its memory.

## Hosting

- **One Vercel project** (`vercel.json`) serves the website and the API on one domain, so the cookie works without cross-site rules. It runs in Mumbai.
- **The worker** is a container on LiveKit Cloud in Mumbai. The free plan allows 5 calls at once and stops an idle worker, so the first call after a quiet spell takes longer to start.
- **`HOSTED=1`** is set only there. It gives the worker its own agent name, so a worker on a laptop never answers public calls. It also ignores `LOCAL_OWNER`, and deletes each opening in a cloned voice once it is used.
- **Only `scripts/deploy.sh` deploys**, and only what is committed. Pushing to GitHub doesn't.

## M6: contact sync from a mobile phone (merged into M31)

**Goal:** pick people from the phone's contacts instead of typing them in.

- **Only the people chosen.** The app never receives the whole address book. It asks for names and phone numbers, nothing else.
- **Importing is not consent.** An imported person starts with no consent, and the existing rule blocks every call until it is recorded. Relation, age and time zone still have to be filled in: contacts don't hold them, and a wrong guess about age would switch on mood notes for a child.
- **"Stop calling me" stays with the number.** A stop also saves a keyed hash of the phone number, never the number itself. The key stays on the server, because phone numbers are easy to guess from a plain hash. Deleting the person keeps the hash, so adding the same number again starts them as stopped.

### What phones support (checked 25 December 2026)

| Phone | Picker in the browser | What we do |
|---|---|---|
| Android, Chrome 80 or later | Yes: [`navigator.contacts.select()`](https://developer.chrome.com/docs/capabilities/web-apis/contact-picker). Several people at once, and there is no "select all". | Use the picker |
| Android, Samsung Internet | Versions 14 to 21 offered it, but it [failed on opening](https://github.com/mdn/browser-compat-data/blob/main/api/ContactsManager.json). Later versions removed it. | Contact file |
| Android, Firefox | No | Contact file |
| iPhone, any browser | Off by default. Safari has it only as an experimental setting. | Contact file |
| Computer | No | Contact file |

The picker needs HTTPS and a tap, and must be asked for every time. It drops labels such as "mobile", so someone with several numbers needs a choice. It is still an experimental standard: check for it when the page runs, and offer the file if it fails.

### Fallback: a contact file (.vcf)

1. On iPhone: Contacts, Lists, touch and hold a list, [Export](https://support.apple.com/guide/iphone/export-contacts-iph075ddebf2/ios), and keep only name and phone. The page shows these steps.
2. The browser reads the file. **It is never uploaded**, because it may hold the whole address book.
3. The names appear with nothing ticked. Only the ticked people's names and numbers are sent.
4. Typing someone in always works too.

### Work

- Database: the phone number on `people`, and a table of stopped number hashes for each space.
- Numbers are put in one standard form first, so that `098…` and `+91 98…` match.
- Tests: an import never sets consent, a stop survives delete and re-add, unticked people are never sent, numbers match across formats, broken files are refused.
- Needs an Android phone and an iPhone to test, and HTTPS, so it is easier once the link is live.

### Limits

- Someone added without a number still loses their stop when deleted.
- The stop holds within one space. Making it hold for everyone would let any visitor block a stranger's number. Deleting the whole space removes it.
- Nothing dials the number. Calls still open from a link until the phone line exists.

## M7: first-time setup (built)

Shown the first time someone opens their space. It uses the private space from M5, with no login. Every step can be skipped, and progress is saved, so Today can offer "Finish setting up" until it is done. The steps are also reachable later from People and My voice.

| Step | What happens | Asked for or added |
|---|---|---|
| 1. How it works | Three short screens: you send them a call link, you join, or the AI keeps them company and you get a recap | Asked for |
| 2. What is kept | One screen before anything is typed: what is saved, for how long, how to delete it, adults only | **Added** |
| 3. Your name | Typed, then played back as the call will say it | Asked for; hearing it is **added** |
| 4. Microphone and sound | Says a few words and hears a sound, with help if the browser blocked the microphone | **Added** |
| 5. Your voice | Tick the box, then read a short text aloud. Skipped: calls open in an AI voice | Asked for |
| 6. Your people | From contacts (M6) or typed in, with relation, age, time zone and consent. Comes with a ready message for asking them | Asked for; the message is **added** |
| 7. A practice call | With the practice person. The user plays both sides | Asked for |
| 8. Ready | Where to find people, recaps and delete. The recap itself shows at the end of the practice call | **Added** |

Why the added steps:

- **What is kept:** people should know before giving a name or a voice, not after.
- **Hearing the name:** a name typed in other letters than the call's language uses can come out wrong.
- **Microphone:** a blocked microphone breaks both the recording and the practice call, and neither says why until late.
- **A message for asking them:** consent has to come from the person, and most users won't know how to explain this app to a parent.
- **Ready:** the recap is the point of the app, so setup should end on one.

### Work

- Mostly new screens around parts that exist: the name, consent, recording, person form, practice call and recap.
- Database: which step they reached, and when they finished or skipped.
- Step 6 works with typing alone, so M7 doesn't depend on M6.
- The practice call and voice count towards the visitor's daily limits.
- Tests: skipping everything still leaves a working app, setup resumes where it stopped, a voice still needs both consents, and a person still needs consent.

## M8: landing page (built)

What someone sees at `/` before they have a space. Anyone with a space still goes straight to Today, and can reach this page from a link.

1. **What it is,** in one line, with "Try it".
2. **How a call goes,** with both endings: you join and the AI leaves, or the AI chats and sends a recap.
3. **What the other person needs:** no app and no account. They open a link you send them. This is the first thing people ask.
4. **See and hear it:** an example recap and an opening in an AI voice, both labelled as made up.
5. **The promises:** it always says it's an AI, it asks for consent, "stop calling me" works, private things stay private, and a mood note uses only their words.
6. **What doesn't work yet,** in plain words.
7. **What each Sarvam model does.** `/how-it-works` moves in here.
8. **Privacy page:** what is kept, for how long, who handles it and how to delete it. M9 needs this too, because Google's sign-in screen links to it.

Also a title, description and picture for when the link is shared. The page must load fast and work without a microphone.

The idea behind the look: a string telephone, which works only when someone pulls it tight. The page is static. `next.config.ts` shows it at `/` when the browser has no `space` cookie.

**Checks:** it reads well on a phone, "Try it" starts setup, someone with a space skips it, and it claims nothing the app can't do.

## M9: sign in to come back (built)

The brief ruled out login. The user has since asked for it, so that people can come back to their space.

- **Optional.** "Try it" still works with no login. After setup, the app offers "Keep my space", because by then there is something worth keeping.
- **Google sign-in through Supabase Auth first.** An email code can follow. Supabase's own email service sends only to the project's team, 2 an hour, so email needs a separate mail provider.
- **Signing in keeps the space they already have.** Its three-day limit goes. Signing in on another device opens the same space.
- **If that device already has a different trial space,** the saved one opens and the trial one expires as usual. Telling them first isn't built.
- **The database stays closed to browsers.** The API checks the sign-in, then sets the same httpOnly cookie as today.
- **Daily limits stay.** The code now treats any space without an end date as the owner's, with no limits. "Owner" must become its own field before any space is kept.
- **Name and email are kept in our tables too,** until they delete everything (online since 27 December). The owner uses the email to name accounts for the phone line. The first name replaces the made-up one, never a name they typed.
- **Deleting everything** also deletes the sign-in account and the voice at Sarvam. A kept space stays until its user deletes it, decided on 27 December. Visitors' spaces end after three days.

**Scoped again on 25 December.** Google only, through Supabase Auth. Vercel hosts it, and its own "Sign in with Vercel" is only for people with Vercel accounts. Email codes wait, because they need a mail provider.

1. An `is_owner` column and an `auth_user_id` column. Limits and expiry stop relying on "no end date".
2. "Continue with Google" on the landing page, at the end of setup, and in Settings.
3. The API exchanges the sign-in for our own cookie. The browser never reads the database.
4. Sign out, and delete everything including the sign-in account.

**Needed from the user:** a Google Cloud sign-in client, with its keys entered in Supabase. Showing the app's name and logo on Google's screen needs a check by Google that may take a few business days. Without it the screen shows the Supabase address.

**Checks:** nobody can open another person's space, a signed-in visitor still has limits, signing out closes the space on that device, and deleting leaves nothing behind.

## M10: more languages (built, 11 languages for calls and screens)

**Calls:** 11 languages work. The language is chosen for each person, and for a practice call just before it. The messages and the page for the person called follow it.

**The user's screens:** the same 11, chosen by the user in setup, on Settings or by "Try it". The landing and privacy pages, and the notes and questions from chats, are in English.

Asked for: English, two more Indian languages and Spanish, on top of Hindi.

| Language | Screens | Calls with Sarvam models |
|---|---|---|
| English | Yes | Yes |
| Bengali, Telugu, Tamil, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Odia | Yes | Yes. Hearing, speaking and cloning all list them |
| **Spanish** | Yes | **No.** Saaras, Bulbul, cloning and 105B don't list it. Only Sarvam's dubbing does, and it can't hold a live call |

- **Two settings:** the user's language for the screens, and each person's language for the call. They can differ.
- **Bengali is the regional language,** chosen by the user, who understands some of it. The AI keeps the same voice speaker in Hindi, English and Bengali. Kannada was dropped because nobody could check it.
- **Every fixed line needs a check by a fluent speaker.** Done, says the user on 27 December, except for texts added since. It covers the AI disclosure, consent, stop, the 112 line and the goodbye. A model never translates these during a call.
- **Prism is tested in each language** before that language is switched on. A missed "stop calling me" or emergency blocks it.
- **When Prism doesn't answer,** 105B and word lists in all 11 languages look at the turn for only those two things, one of them is enough, and Prism is asked again during and after the call. Only Prism makes a stop final: found by anything else, or if nobody could read a turn, it pauses our calls until the user has asked the person. An emergency counts at once.
- English comes first. Judges who don't speak Hindi can then try a call.

### The other eight (built 26 December)

Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Punjabi and Odia, for calls and for screens. Hindi screens too. That makes 11 languages everywhere.

**Why 11 and not 23.** Saaras hears 23 languages, but Bulbul speaks only these 11, and 105B and Prism list the same ones. In the other 12, the AI could listen and not answer.

**Tried on 25 December, eight languages, six made-up replies each:** Prism caught every stop request (0.96 or more) and every emergency (0.97 or more), and stayed under 0.1 on the harmless ones. That is a first look, not the test that switches a language on.

| Part | Work |
|---|---|
| Calls | Openings in five styles, every fixed line, the AI's instructions, recap prompts, stop examples, and the page for the person called |
| Safety | A Prism set for each language, as for Bengali. A language stays off while it misses any stop request or emergency, including ones said in Hindi |
| Screens | Every text in `web/lib/words`, in 9 new languages. Each file loads only when chosen |
| Choosing | A list in setup and on a new Settings page, with each language in its own script. It replaces the two buttons. The landing page's "Try it" keeps it too |
| Checks | Independent back-translation of every safety line, one live call in each language, and every screen at phone width, because Tamil and Malayalam words are long |

- **The AI's voice changes.** The speaker used now exists only in Hindi, English and Bengali. The user should listen to the others.
- **Odia** is `od-IN` in most Sarvam APIs and `or-IN` in live listening.
- **Marked as new** until a fluent speaker has checked them. Done, says the user on 27 December, except for texts added since.
- **Stay in English:** the landing and privacy pages.
- **Not included:** Spanish, and the 12 languages Bulbul can't speak.

**How it turned out:**

- Prism gets 256 to 261 of 266 made-up replies right in each new language, with no missed stop request or emergency. The usual mistake is the safe one: a story such as "I told him not to keep phoning" counts as "stop calling me".
- A plain Telugu stop once got only 0.42, so the bar for a stop is 0.35 in all eight.
- Sarvam 105B's drafts of the screens had wrong meanings and mixed scripts, so every text was written by hand.
- The safety lines were translated back with Sarvam Translate. That caught unclear wording, not every mistake: it is no fluent speaker.

**Decision for the user:** Spanish calls need another company's models, which breaks the Sarvam-only rule. The plan is Spanish screens at most, after the hackathon.

## M11: the times that really suit them (built)

- **Nothing is assumed.** The time zone must be chosen when adding someone. Until times are set, the app says it doesn't know what suits them. People saved earlier with "Any time" count as not set.
- **What can be set:** usual times (days, from and to), one-off times, and dates to avoid, all on their clock. The user's own time is shown beside it when it differs.
- **Consent and "stop calling me" still hold** on top of this (until 29 December 2026 also 9 AM to 8 PM), and confirming can't get past them.
- **Outside their times** Today doesn't suggest them, except after an emergency or two low calls. Making a call link needs the user to confirm, and the API checks that.
- **A date to avoid wins** over any other time. One-off times that have passed count for nothing.
- **A better time given on a call** is offered on the person's page. The user adds it with one tap, as one hour. After a chat with the AI it may only be a guess, and the page says so.
- The logic is in `core/availability.py`. `people.good_time` is no longer used. Drop the column once nothing live reads it.

## M12: age groups (built)

It used to be only "18 or over" or "under 18", and only decided whether mood was noted.

- **Groups, not birthdays:** under 13, 13 to 17, 18 to 39, 40 to 59, 60 to 74, 75 and over. This keeps less about a person.
- **What changes with the group:** how relaxed or formal the AI is, sentence length, and what it asks about when there is nothing of theirs to go back to. It never mentions or guesses their age.
- **Two switches for each person:** "speak slower" (0.85 of the usual pace, in every voice) and "wait longer" (0.9 s of silence ends a turn instead of 0.5 s, and 2.5 s more in the middle of a sentence instead of 1.2 s). They start switched on at 75 and over, because plenty of people need neither.
- **The voice stays the same.** The AI is one character, so its Bulbul voice doesn't change with age. This departs from the first plan.
- **The cloned voice stays the user's own.** Only its pace may change.
- **Under 18:** no mood and no chat with the AI. If the user can't join, the AI says so and ends the call. The user is asked to get a parent's yes too. India's data protection law (section 9) asks for a parent's consent and bans monitoring children's behaviour. We only ask the user to confirm it; we don't verify it.
- **Crossing 18** in an edit clears the person's consent, because what they agreed to has changed.
- People already saved keep "18 or over" or "Under 18" until the user picks a group.

## M13: try Sarvam Voice Agents (merged into M32)

Sarvam's own platform for calling agents (Samvaad), with phone numbers. A small trial beside the app, not a replacement.

| | LiveKit with Sarvam models (now) | Sarvam Voice Agents |
|---|---|---|
| Two people talk and the AI leaves, in the browser | Yes | Call transfer works on phone calls only |
| Opening in the user's cloned voice | Yes | Cloning is for enterprise customers only |
| Nothing recorded | Yes | Calls are recorded by default, and data is kept for at least a day |
| Prism reads every turn, and code decides every move | Yes | Sarvam's platform runs the conversation. Tools and hooks can call our code |
| Phone numbers | Needs a provider such as Vobiz or Plivo | Rent one: ₹59 for 30 days, after an identity check |
| Price before GST | Each model, about ₹15 for 10 minutes (estimate) | ₹3.50 a minute, plus ₹0.40 a minute for the phone line |

The Sarvam models are largely the same in both. LiveKit carries the sound and holds the room.

**The trial answers:** can the disclosure be a fixed line, can recording be switched off fully, does "stop calling me" reach our database during the call, and how good is it on a real phone line. It uses made-up people and the user's own phone. It decides which route M14 and M15 take.

**Decided on 25 December:** LiveKit stays for the app. LiveKit can ring real phones through a provider such as Vobiz, so phone numbers alone are no reason to switch.

**Checked again on 25 December, in Sarvam's docs.** We haven't built anything on it yet.

- **It can do:** browser calls through a web SDK, a fixed greeting that no model writes, and API calls during a chat. The key can stay on our server behind a proxy.
- **It can't do:** keep nothing (0 days isn't supported for Voice Agents, so 1 day is the shortest), hand over to the user in a browser call, use our own models or Prism inside the call, or use a cloned voice without an enterprise plan.
- Every connected call is recorded by default. The docs name a setting for the joined recording, `enable_stitched_audio`, but not how to turn it off.

**What Sarvam's assistant, Genie, says about the platform.** The user passed this on. We haven't tested it.

- **Voice:** library voices only, with pace and pitch. No cloning. (The docs offer cloning to enterprise customers.)
- **Transfer is one-way.** The AI leaves the call and can't come back. If nobody answers, the caller hears ringing until voicemail or the call ends. So "ring me for 20 seconds, else the AI carries on" can't be built there. This breaks our second ending.
- **The safe pattern:** the agent talks for the whole call and transfers only when the caller clearly asks. It first says what to do if nobody picks up: "hang up and call me back on this number".
- **Later hardening:** a status endpoint, so that it offers a transfer only when someone can answer, and voicemail on the agent's line. The platform handles language detection, so the agent shouldn't try to.
- **Build order:** define the conversation, set languages and voice, write the flow (opening, chat, transfer offer with the retry line, goodbye), set voicemail and silence prompts, then test in the playground before using a real number.

This suits M15, a line they can call, better than M14.

**New direction, 26 December.** The user wants the app to move onto Sarvam's own platform over time: one supplier, one bill, one place for phone numbers, languages and call logs. This is a goal for after the hackathon, not a start. Nothing is built before a go-ahead.

- **First step: M15, a number they can call.** It needs nothing that Voice Agents lacks. Someone calls, hears a fixed line that it is an AI, leaves a message, and says when a call would suit them. It reads out no earlier notes.
- **Second: M14, ringing their real phone.** Voice Agents can dial out, but can't do "you're busy, so the AI carries on". It would need another ending.
- **Stays on LiveKit until Sarvam offers it:** the browser call with two people, the cloned opening, Prism on every turn, live translation, and keeping nothing.
- **Kept apart:** settings and code go in `voice-agents/`, with setup steps and no keys. The main app doesn't depend on it.
- **What has to change at Sarvam first:** calls are recorded by default, and the shortest time they are kept is one day. Until recording can be switched off, only made-up people and the user's own phone, and the README says so.
- **To answer before building:** can `enable_stitched_audio` be switched off by us, and can a "stop calling me" reach our API during the call? A webhook after each call sends the transcript and the caller's number, which is personal data.
- **The two rented numbers** renew every 30 days from the same credits as the app. If the credits run short, a number is lost at once. They belong only in `.env`.

## M14: ring their real phone (merged into M32)

- Needs the phone numbers from M6, a rented number, an identity check and a budget.
- **Route A, preferred for now:** keep our worker, and connect LiveKit to an Indian provider. This keeps the cloned opening, Prism and no recording. Calls must stay inside India's network.
- **Route B:** Sarvam Voice Agents, if M13 goes well.
- The user also gets a call or a notification, so they needn't keep the page open.
- **Law first.** TRAI's rules of 18 September 2026 cover calls started by software or using an artificial voice. Each entity must tell its phone company beforehand, or the calls count as spam. Whether calls to family are covered isn't clear, so ask the provider before the first call.
- Consent, stop, calling hours and their own times (M11) apply as they do now.

## M15: a number they can call (online for the owner, the rest merged into M32)

The current design and the comparison with LiveKit are in [phone-line.md](phone-line.md). Where the points below differ, that file is right.

- They dial one number from any phone and the AI answers. This suits older relatives, who then need no link.
- The app knows them by their number (M6). An unknown caller hears that it's an AI, and nothing about the user.
- Caller numbers can be faked, so the AI never reads out earlier notes on an incoming call.
- The user is asked to join, as on outgoing calls. A "stop calling me" said here counts too.

## M16: two languages, one family (built 26 December)

They speak Bengali, and the user reads and hears Hindi or English.

**Settings.** There is one language for the user, the one their screens are in, chosen in setup or Settings. Recaps follow it too, so there is no second "language I understand" to set. Each person has a language for calls. When the two differ, the app offers to translate live, with a switch on the person's page. It was off at first, because many people read English screens and still talk Hindi at home. Since 29 December it is on for people added from then on, as the user asked, with the switch in sight before every call.

**Part 1: everything written (built).** Recaps, messages, mood reasons, suggested questions and "call me at seven" arrive in the user's language. The notes are kept in English, and translated after the privacy checks, so a translation can never bring back something private. Sarvam 105B translates them, because it knows from the relation how to speak about someone. Sarvam Translate does what the person said themselves. Prism and plain code check every line, and one that fails stays in English.

**Part 2: the live call (built).** When the user joins, the AI stays as an interpreter instead of leaving.

- Each side hears the other's real voice, lower, then the translation in the AI's voice. Both also see it as text.
- **The cloned voice is never used for this.** It speaks only the opening and approved messages.
- **It changes a promise.** Today the AI leaves when the user joins and hears nothing more. With translation on it has to listen. Both people are told in a fixed line, the page shows the elephant for the whole call, and nothing said is saved, summed up or scored for mood. Either of them can send the interpreter away.
- "Stop calling me" and emergencies still count. In an emergency it says the 112 line and leaves the two people connected.
- With the same language on both sides, nothing changes: the AI leaves.
- Off for under 18.

**Measured on 26 December:** 105B translates a sentence in about 0.2 s, against 0.6 s for Sarvam Translate, which steps in when 105B fails. In test calls the translation was heard 1.5 to 1.9 s after the sentence ended. **Cost:** about ₹4 a minute (estimate), because both sides are heard, translated and spoken.

**Times and amounts (28 December).** The check compared sets of digits, so it refused 528 of 720 clock times although they were right, and let 9:20 through for "20 minutes to 9". Now both sides are read as times, dates and amounts, in digits or in words, in all 11 languages (`core/said_numbers.py`). One fault is out of its reach: asked to write down "चार बजने में बीस मिनट" (3:40), Saaras itself sometimes writes 4:20.

**Risks:** the echo of the interpreter being translated again, two people talking at once, and guesses about gender. In the test, Sarvam gave a speaker of unknown gender the feminine form in Hindi.

**Checks:** a live call between two synthetic people in different languages, a stop request and an emergency during translation, proof that nothing from it reaches the database, and that a same-language call still loses the AI.

## M17: a calendar of who to call, filled by voice (built)

Asked for on 26 December. Today picks one person for now. The calendar shows the days ahead, and the user can add to it by talking.

**The calendar.** A tab, "Calendar", with a strip of days that begins at today, and the whole month one tap away, from last month to a year ahead. It was a list of days at first; the user asked for months to swipe through, then for a strip with a card for each person. Marks show which days have something, because names don't fit in a cell on a phone. Tapping a day shows who to call and why. Days on which they talked are shaded, for the last month. It has three kinds of entry, and only the first is stored as new data:

- **Reminders** the user made: a person, a date, a time, an optional note ("ask about the knee") and an optional repeat (every day, every week).
- **Times they asked for** on a call ("call me at seven").
- **Suggestions**, worked out from how often the user wants to talk and the times that suit the person (M11). They look different, and one tap turns one into a reminder.

**Adding one by voice.** The user holds a button and says "remind me to call Mammi on Sunday evening".

- It uses **Sarvam Dictate**, `POST /v2/dictate`, for clips of up to 30 seconds. It returns finished text, and with `output_rules` it also fills in a form as JSON.
- We send the names of the user's people as its `vocabulary`, and today's date and their time zone in the rules, so that "Sunday" becomes a date.
- **Nothing is saved from speech alone.** The app shows what it understood in the form, and the user presses Save. Plain code checks the person, the date and the time. A name that matches nobody, or two people, is asked about.
- The form also works without voice.

**Rules that carry over.** A reminder never calls anyone by itself. It opens the usual screen, so consent and "stop calling me" still decide. Someone who asked for calls to stop drops out of the calendar. The recording isn't kept. Dictation costs money, so it goes through `allow()` with a daily limit.

**How the user is reminded.** In two steps:

1. The entry shows on Today and in the calendar, and "Add to my calendar" gives a file that the phone's own calendar can open and ring for. This needs no permission.
2. Later, notifications from the website. On an iPhone they work only once the site is on the Home Screen. Writing straight into Google Calendar needs one more Google permission after M9, and Google may have to review the app first (to be checked).

**Work:** a `reminders` table, deleted with the person and the space; `core/reminders.py` for the days ahead; `sarvam/dictate.py`; the page and form in 11 languages; the privacy page.

**Check first:** how well Dictate gets days and times in Hindi, Tamil and Bengali, on a made-up set of sentences. 105B got spoken times wrong in M16. Sarvam's page uses a pre-release SDK for Dictate, so we would call it over plain HTTPS.

**Tests:** a stopped person never appears, a reminder can't skip a calling rule, nothing is saved before the user confirms, and an unknown name is never guessed.

## M18: "This month", something to remember (built)

**One thing to remember.** After a call, the user can say one thing they want to keep, for 30 seconds at most. Sarvam Dictate writes it down, with the names of their people as its `vocabulary`. They can edit it, and nothing is saved until they press Save. The recording isn't kept. If `degraded` isn't null, the text is only the raw transcript, and the screen says so.

**The page.** "This month" shows, for each person, the days they talked and up to three moments: lines the user saved, and notes from the AI's chats that they may already see. Fewer than two moments: no page.

**A job for Token Factory.** An open model on Sarvam's Token Factory (DeepSeek V4.1 Flash) chooses the moments and writes the title.

- **It chooses by number.** It gets a numbered list and returns up to three numbers and a title of six words at most. The page shows the lines exactly as they were saved, so the model can't invent a memory.
- **Only the title is its own writing.** Prism checks it against the chosen lines. If that fails, the title is "This month with Mammi", and plain code picks the newest three.
- **It sees only what the user already sees.** Never a transcript, a private subject, a mood or an `avoid` note. A test holds this.
- **Why here:** it is a new job, so nothing that works today depends on it, and the page still works when the model doesn't answer. Writing the recap question with it would cost more than 105B and show nothing new.
- **It changes a claim.** "No other AI models run in the app" becomes "Every model runs on Sarvam. An open model on Sarvam's Token Factory picks the moments for This month, from lines you can already see." The README, the landing page and the rule in `CLAUDE.md` change with it.
- `reasoning_effort="none"` on every request, because hidden reasoning is billed.

**As built:** the page covers the last 31 days, so it isn't empty on the first of a month. It opens from the calendar, below the days ahead. Someone's kept lines are also on their own page, where they can be deleted.

**Later:** a card for the other person, sharing, saving it as a picture, listening to it.

**Never on the page:** mood, private things, `avoid` notes, emergencies, a "stop calling me", missed calls, or a count that could make someone feel guilty.

## M19: a letter from home, with Document AI (built)

The user photographs a handwritten letter, a note or a family recipe. It becomes text they can keep as a moment in "This month" (M18), next to the person who wrote it.

**How it works**

1. The user takes or picks one photo. The browser makes it smaller and turns it into a JPEG, because iPhones save HEIC.
2. The API sends it to Document AI Parse: `POST /doc-ai/v1/job/parse` with `language`, `content_type="handwritten"` (or `mixed`) and `output_format="md"`. It is a job: we ask for its status until it is done, then fetch a ZIP with the text. The screen shows that it is reading.
3. The text appears beside the photo for correcting. **Nothing is saved until the user presses Save.**
4. The photo is never saved by the app.

**Rules**

- One page at a time, behind `allow()` with a daily limit. Parse costs ₹0.50 a page.
- The screen says before the photo: no medical, bank or identity papers. Prism checks the text, and the app refuses to keep one that looks like it.
- A letter is somebody else's words. It is shown only to the user, and the AI never brings it up on a call in this version.
- Deleting the person or the space deletes the text.

**What Sarvam keeps.** Its page on data retention says that everything is kept with no end date until the owner of the workspace sets a period, and that Document AI has no setting of its own yet, only the one for the whole workspace. So that has to be set first, and `/privacy` has to say what is true.

**As built:** the text comes from `get_results`, so there is no ZIP to open. Jobs take about 1.5 s. A letter is a longer row in `moments` (4,000 characters), and "This month" shows it as one line that opens. Since 26 December the user can let the AI bring up one kept thing at a time: for a letter, only a short note they approve. One of Sarvam's pages says 45 days for Document AI, so the app only says "for a time". Real handwriting still has to be tried.

**Check first:** ten made-up handwritten pages in Hindi, Bengali, Tamil and English, and how long a job takes. If handwriting comes out badly, the feature says "printed or clearly written" or stays off.

**Tests:** nothing is saved before Save, a refused paper is not kept, the photo is not kept, and deleting removes the text.

## M20: apps for Android and iPhone (Android rings, the rest merged into M31)

Asked for on 26 December. Not before the deadline.

**Recommendation: one cross-platform app, made with React Native and Expo.** Not two native apps, and not the website in a wrapper.

The reason to have an app is that **their phone can ring**. Today they have to tap a link. On an iPhone that needs Apple's CallKit and a special kind of push message, and on Android its Telecom library.

| Way | For | Against |
|---|---|---|
| **React Native with Expo** | One codebase for both. LiveKit has a React Native SDK. A community module, `expo-callkit-telecom`, covers ringing on both and works with LiveKit's. The rules, texts and API stay as they are | The screens are built again. The ringing module is young and made by one author, so test it first |
| Two native apps (Swift and Kotlin) | Most control over ringing | Everything twice, for a team of one |
| The website in a wrapper (Capacitor) | Fastest, reuses the screens | We found no ready plugin for ringing. Apple refuses apps that are only a repackaged website (guideline 4.2) |

**In this order:**

1. **The website on the Home Screen,** with notifications. Needs no store. On an iPhone, notifications work only after it is added there.
2. **A trial of ringing** on one iPhone and one Android phone: locked, in another app, and in silent mode. If this fails, stop.
3. **The app for the person who is called.** It only rings, connects and has "stop calling me". This is where an app helps most.
4. The user's screens in the same app.

**Rules that carry over.** Consent, the hours people chose and "stop calling me" are decided on our server before a phone rings. The app must not ring for anything else. The opening still says that it is an AI.

**What the stores ask for**

- Both need a developer account, which costs money, so ask first. Check the price then.
- **Apple:** an app with Google sign-in must also offer a login that protects privacy, such as Sign in with Apple (4.8). It needs a privacy policy with a way to delete data (5.1.1), so the privacy page needs its contact address first. Every such push must show as a call at once.
- **Google Play:** a personal account made after 13 November 2023 needs a closed test with at least 12 testers for 14 days in a row before the app can go public.

**Goes with:** M6 (contacts, to invite people) and M14 (phone calls, for people without the app).

Sources, read on 26 December: Apple's App Review Guidelines, Google Play's testing requirements, and LiveKit's community forum. What the ringing module can do is its author's word, not tested by us.

## M21: call setup that survives Sarvam's limits (built)

At most 3 speech requests at a time in each call. Only the opening and the safety lines are waited for, and a refused line is asked for again. See `worker/clips.py`.

## M22: "Same time next week?" (built)

After a real talk, one press makes it weekly, at a time that suits them, with a file for the phone's calendar.

## M23: the thread, and one question (built)

- **The thread:** one bead for each day the user and that person really talked. Chats with the AI never add one, and no bead is ever taken away for a missed day. A tap shows the date and what the user kept that day. Small charms at 5, 10 and 25.
- **The question:** before a call, one light question from a fixed list, with separate ones for family and friends. The user can guess or skip. After the call: "I got it" or "They surprised me", and the answer can be kept.
- Nothing about health, money or people who have died. No points, ranks, streaks or guilt.

## M24: check how numbers sound (merged into M33)

`scripts/eval_spoken_numbers.py`: in each of the 11 languages, the AI's own voice and pace speak 5 made-up sentences with a time, date or amount. Saaras writes them down, `core/numbers.py` compares, and the mismatches are saved to listen to. About 110 short Sarvam requests, so ask first, and never during live calls.

## M25: the "Miss you" page (merged into M31, maybe not needed)

A simple page the other person can keep. One large button opens WhatsApp with a short message in their language and the app's link. They choose who gets it and press send. No login, nothing stored, and no names in the web address.

## M26: a memory card (built with M27, online)

One line the user picks becomes an image for the phone's share menu, with a preview first. It reminds the user to share only what the other person would be happy with.

## M27: family together: messages in your voice, circles, the week plan (week plan online, the rest built)

**Both versions of the week plan are online.** Online since the night of 27 December: the club, the question "a man or a woman?" for messages in the user's own voice, and questions made from recaps. Messages in the user's own voice are on since 28 December, and so are those questions.
- **Messages** work as below, off until `OWN_VOICE_MESSAGES=1`. They arrive by a link, not yet in the phone app, and go to one person, not to a circle. No sound is kept: it is made again each time, at most 5 times for each message.
- **Family and Friends** with the plan in plain code, under Calendar. The People tab keeps its name.
- **The whole plan in the calendar** (second version). "Use this plan" makes reminders of the user's own calls, as before, and shows the others' calls on their day in a lighter style.
- **The agent has a new job** (second version). It was first made to improve our plan. It works, but a search on our own computer found no better plan than ours for 3 of 4 families, and in the fourth the agent only matched it. Now it does what code can't: it understands a change in the user's own words, such as "Kavya is travelling till Thursday". Code still makes every plan. It is on since 27 December, tried once with a made-up family.
  - Known from the first version: a turn takes about 6 s and costs about ₹0.20. Sarvam answers a tool result with a stream, and adds about 9,000 tokens of its own to every step.
  - Sarvam attaches Web Search and four file skills to a new agent, whatever its settings say. `scripts/plan_agent.py make` takes them away and deploys nothing while one is left. The settings also refuse every tool but ours.
  - The first test of the new job (27 December, 34 sentences) gave no change at all: 31 questions and 3 times no answer. Nothing unsafe came back. Since then every field of its answer has a value, "none" in place of null, it says first what it understood, and the instructions have examples. Then `scripts/plan_agent.py compare` tried the same 34 sentences three ways: with a little thinking first 34 were right (7.5 s in the middle, 14.4 s at most), without thinking 19, and without `try_changes` or thinking 27, with days and people it had guessed. So it thinks first. These sentences were used to fix it, so only the other 31 say how good it is: 29 were right (8.1 s in the middle), all 27 everyday ones among them. In one with three wishes it mixed up who takes over from whom, and one got no answer within 25 s, which changes nothing. Code now refuses calls that would go to someone who has no time then.
  - It is a **Cowork** agent (Managed Agents): made through that API, it is listed in the user's account under Cowork > Agents.
- **Club is left out.** It needs its own list of questions, written and checked in 11 languages by someone fluent.

Three parts. Messages in the user's voice come first, because they need no circle. Then circles with the week plan, as described below. The memory card (M26) goes with them.

### Messages in your own voice

Asked for on 26 December, as part of this milestone.

1. The user types or speaks a short message to one person, or later to a circle.
2. If the other person's language is different, the app translates it and shows it back in the user's language too.
3. The user hears it in their cloned voice and presses **Send**. Changing one word means hearing it again.
4. It arrives in the app or by a link. A fixed line comes first, in the AI's voice: this is a message from the user, spoken by an AI copy of their voice.
5. They answer by talking. The user reads the answer in their own language. The answer's sound is not kept.

**Rules, each with a test**

- The voice says exactly what was approved, and nothing is sent without that press. Nothing is written or suggested by a model.
- The fixed line can't be skipped or reworded.
- Only to people who agreed to calls. A stop blocks messages too. Their quiet hours hold.
- Only the user's own voice, with the consent that is already needed. Without the voice its messages can't be heard any more. Their written line stays in the user's chat (since 28 December).
- An answer is checked for a stop and an emergency, like anything said to the AI.
- A daily limit, because each message costs speech.

### Circles and the week plan


Asked for on 26 December, then checked against Sarvam's pages and our code.

**Why.** In many families everyone calls the parents on Sunday and nobody on Wednesday. The app knows when each person likes to be called and when the user last talked to them. A plan for one week shares the calls out. The aim is more real calls, not more time in the app.

**What the user sees**

1. They add up to 5 adults who also make calls: a first name and when they are usually free. These need no account, and we contact none of them.
2. "Plan our week" shows up to 7 calls: the day, the time, who calls whom, and one thing to ask.
3. "Change something" marks what changed. They choose "Use this plan" or "Keep the old one".
4. The user's own calls become ordinary reminders. A reminder still never calls anyone.
5. "Send to the family" opens the phone's share menu with the plan as text. We send nothing ourselves.

**Three kinds of circle,** with the same screens and checks. Family first and finished, then Friends (new pairs each week), then Club (away from training and match times). Someone in two circles is counted once.

**In this order, each with a go-ahead**

1. **The plan in plain code.** Family only, opened from the Calendar. It needs no agent and is useful alone.
2. **The agent,** which suggests and changes plans. Code checks every line.
3. **The Circles tab** in place of People, with Friends and Club.

### Checked with Sarvam's pages (26 December)

| Question | Answer |
|---|---|
| JSON in a fixed shape? | Yes. One retry, then the turn fails with `schema_mismatch`, and we use our own plan |
| "Change something" in the same conversation? | Yes, a session remembers. It runs one turn at a time |
| A new package? | The first version used plain HTTP. The second uses Sarvam's own `sarvam-managed-agents`, loaded only when it is needed |
| Which model? | Set `sarvam-105b`. The default is an open DeepSeek model, which our rules allow only for "This month" |
| No web access and no tools? | **Must be set.** A new agent has every built-in tool on, web search included |
| Can we delete a session? | Yes, but **not one made with an end user ID**: that fails with `404`. So we don't use end user IDs. Our server knows whose session it is |
| How long does Sarvam keep it? | Not stated for Managed Agents. The data policy has no line for it, and without a workspace period data has no end date. So we delete each session when the plan is used, dropped or a day old, and test that it has also left the session log |
| What does it cost? | No price is given for Managed Agents. The model costs ₹10 for a million tokens in and ₹25 out, so a plan should cost far less than ₹1. Measure it |

### Changed from the first idea, and why

- **Code makes the plan first, the agent improves it.** The rules are exact, so code can always follow them. Sarvam itself advises a plain model call when one reply is enough. The agent earns its place by understanding changes in the user's own words, and by calling one function of ours, `try_changes`, to correct itself before it answers. It has no other tool.
- **Each caller needs a time zone.** Without it, "free after 7" means nothing for someone in Dubai.
- **Good times can be unknown.** Empty means the user hasn't said, never "any time". Such a call gets a day and "ask them what time suits", not an invented time.
- **Kept lines stay out of the first version.** They are only for the user, and the switch they have is for the AI, not for sending to the family. Questions come from our fixed list.
- **"Ask about her tulsi" can't be a question.** It isn't on the list, and it shows someone's gender. Club needs a new list, checked in 11 languages.
- **Changes by buttons first, and they stay.** In free text a name can be misspelt, or belong to someone we don't know. Names in the circle are found by their sound, in any script, and become labels. If a word could be two people, the user is asked and nothing is sent. A name that isn't in the circle can't be known, so it does reach the agent: the box and `/privacy` say so.
- **A circle holds the user and up to 11 others** (30 December), whatever its kind, so that all of them fit into one family call. Before that a family had no limit and other circles 8. One that is larger keeps everyone and its week plans, until the user changes it.
- **Renaming the tab touches more than the tab:** 11 languages, old links, the texts now being checked, and the film if the tab shows in it. So it comes last.

### Rules, each with a test

- The agent gets the user's sentence with labels such as P1 and C2 in place of names, the days, who calls whom, and the changes so far. Never a name from the circle, the circle's name, a number, a recap, a mood, a private or `avoid` note, a letter or a kept line. Nobody under 18.
- Code drops a line with an unknown person, someone who said stop, no recorded yes, a time outside their good times, a date to avoid, a caller who isn't free, or a second call to someone that day.
- Bad JSON, a timeout or no answer changes nothing, and the user has the buttons.
- A circle's name is shown as typed and never spoken, translated or sent to a model.
- Deleting a circle never deletes people, consent, calls or a stop.
- We don't know when two other people last talked, and never guess. Never show who called least. No scores or guilt.
- Plans and changes go through `allow()`, with a daily limit for each visitor and for everyone.
- `/privacy` says that callers' first names and free times are kept, and what Sarvam gets.

**Before the agent is switched on:** `scripts/plan_agent.py try` with 65 made-up sentences, 5 in each language and 10 difficult ones. Tune on one half and report the other. At least 9 of 10 are right or lead to a fair question, and no unsafe change gets through.

**Not in it:** shared accounts, invitations, group calls, or contacting anyone in a circle. A connector (MCP server) for Cowork comes later at best: it would open family data to other agents, and needs its own sign-in and consent.

Sources: Sarvam's pages on [structured outputs](https://docs.sarvam.ai/managed-agents/features/structured-outputs.md), [sessions](https://docs.sarvam.ai/managed-agents/features/sessions-and-history.md), [end users](https://docs.sarvam.ai/managed-agents/features/end-users.md), [built-in tools](https://docs.sarvam.ai/managed-agents/features/built-in-tools.md), [models](https://docs.sarvam.ai/managed-agents/features/models.md) and [data kept](https://docs.sarvam.ai/api/platform/data-retention.md).

## M28: only my people reach the AI (merged into M32)

Asked for on 26 December. Step 2 is online since 28 December as "Only my people" (M32), and each user of the line switches it on.

**Why.** The user may get 100 calls a day. With forwarding on, every one they miss goes to the AI. Only family and others saved in the app should.

**What it costs without a filter.** Sarvam bills each answered call in whole minutes: ₹3.50, plus ₹0.20 for each 30 seconds on its phone line. So a stranger who hangs up after 5 seconds costs ₹3.70 before GST. A hundred a day is ₹370, about ₹11,000 a month.

**What can't be done**
- Jio's page describes forwarding for the whole number, not for chosen callers. We found no operator in India that forwards by caller.
- Sarvam's "known callers" list doesn't keep others out. It only helps the agent recognise someone.
- Our server is asked who is calling only once Sarvam has the call, so refusing there may not save the first minute.

**Four steps, each useful alone**

1. **Phone settings, no code.** Forward only "when busy". Switch off "when unanswered" and "when unreachable". Then a call reaches the AI when the user declines it, and a stranger's call just rings out. **Test** that the user's operator treats a declined call as busy. Strangers then cost nothing, as long as the user lets their calls ring out or silences them, and doesn't decline. Keep call waiting on, so that a second call rings and isn't sent on as busy. With the phone off nobody reaches the AI. The user has set this; the test is still to come.
   **Blocked calls may still get through.** The user's phone blocks many spam calls by itself. Pages from operators in the US say that a blocked call goes on to voicemail, which is the same path as "when busy". So each one could reach the AI and cost ₹3.70. Not tested on the user's phone. Today shows how many came. If there are many, turn forwarding off and give family the AI's number to ring directly: it costs nothing for strangers, who don't know the number. Blocking spam at the operator, before it reaches the phone, may also help.
2. **"Only my people", a switch in Settings.** Our server already looks up the number. For one that isn't saved it answers with a new mode: one fixed sentence that this line is for saved contacts and that 112 is the number for an emergency, then the AI hangs up. Nothing is written down, saved, shown on Today or notified. It stops the clutter, not the ₹3.70.
3. **Refuse before answering, so that strangers cost nothing.** Needs our own phone provider in front of Sarvam. Plivo's pages say that a rejected call isn't billed. That means a new number, identity papers and a new monthly cost, so only if step 1 isn't enough. **Test** that the call can then be handed to Sarvam with the caller's number.
4. **The Android app on the user's own phone.** Android lets one chosen app screen calls. In a "busy" mode it could decline saved people at once, so that they reach the AI, and leave other calls alone. **Test** whether a call that an app declines is forwarded at all: Android's pages don't say.

**Recommended:** step 1 now, then step 2. Steps 3 and 4 only if the bill shows a need.

**Rules, each with a test**
- "Saved" means someone in the app with a phone number. Someone who said "stop calling me" can still ring and leave a message.
- The AI still says first that it is an AI and that the call is recorded. Sarvam keeps the recording for a day even when we save nothing.
- If the lookup fails or is too slow, the caller can leave a message, as now. Family must never be turned away by our mistake.
- A hidden number, or family on someone else's phone, counts as a stranger. The switch says so. It is on until the user turns it off, since 29 December.
- We keep only a count of refused calls for the day, no numbers.

**Before it goes online:** ring from a saved phone, an unsaved one and a hidden number. Check what each heard, what was saved and what Sarvam billed.

Sources: Sarvam on [pricing](https://docs.sarvam.ai/voice-agents/pricing.md), [incoming calls](https://docs.sarvam.ai/voice-agents/deploy/inbounds.md) and [start-of-call lookups](https://docs.sarvam.ai/voice-agents/build/on-start-on-end-hooks.md), [Jio on forwarding](https://www.jio.com/help/faq/mobile/services/hd-voice/what-is-call-forwarding-service), [Plivo on calls](https://www.plivo.com/docs/voice/api/calls.md), [Android on screening calls](https://developer.android.com/develop/connectivity/telecom/dialer-app/screen-calls).

## M29: the important thing first (merged into M31; online)

Asked for on 26 December. Built for all six screens. The film of 27 December showed them.

**Why.** Each feature added a block to a screen, so the screens grew long and what matters slid down. On a person's page the newest recap now comes after their times, number, app link, mood, kept things and stories.

**One rule for every screen:** the first thing you see answers "what do I need to know or do now?". There is one main button. Everything else is one line that opens with a tap. Nothing is removed, and nothing is more than two taps away.

| Screen | First | Then, one line each | Moves away |
|---|---|---|---|
| **Today** | An emergency, if there is one. Then who rang, one line for each person. Then the one person to call, with the button | Today's reminders | Calls from other numbers become one line, "3 other calls". The notification offer and "Finish setup" go below the button |
| **A person** | Name, when you last talked, **Call**, and the newest recap: how they seemed, what to tell you, what to ask | The thread, their good times, what you kept, older chats | Phone number, app link, language, details, consent and delete go to one page, "Kamla's settings" |
| **Calendar** | The days, and who to call on the chosen one | Good days to come, at most three | One **Add** button, by voice or by hand. "A letter from home" and "This month" become one line each |
| **People** | Anyone who needs you, then those you haven't talked to for longest | | |
| **Ring** | Who, and one button | The voice style and the question to ask | After the call: the recap first, then "Same time next week?" and "Keep this" |
| **Settings** | Language, notifications, your account | My voice | Call languages move to each person. "How it works", privacy and setup go under Help |

**Rules**
- An emergency is always first, open and in red. "Asked us to stop" and "hasn't agreed yet" are never folded away.
- A mood is never shown without its reason, and never on Today.
- Fold with the browser's own `details`, so that it works with a keyboard and a screen reader. Targets stay at least 48 px high.
- No new colours, no counts that push, no words about missed days.
- As few new texts as possible, because each one is written by hand in 11 languages.

**In this order, each with before and after pictures and a go-ahead:** Today, a person, Calendar, Ring, Settings and People. Today and a person's page bring most of the gain.

**Done when,** on a 360 × 740 phone in all 11 languages, the main button of each screen can be seen without scrolling, unless an emergency or a missing consent comes first. Someone who has never seen the app can say within 5 seconds what Today asks of them.

**Watch out:** the film shows these screens. If they change, it has to be made again, which costs a few Sarvam calls. The landing page isn't touched.

**When:** with step 1 of M31, because the Android app will show the same screens.

## M30: someone needs help, first (closed)

Asked for on 26 December, to come before other work. Steps 1 and 2 are online. Step 3 came with M31. **Closed by the user on 28 December.** Proven: made-up emergencies in tests, in text chats and on calls with made-up voices, and one real call with the alert. Not proven: a real person in need, and a locked phone ringing for help.

**As built.** During a phone call the agent says "call 112" and then calls `POST /api/line/help`, which alerts once for each call. The check after the call sends the alert only if none reached the user. The live agent has this tool since 26 December (`voice-agents/README.md`). The notification opens `/help`. On a link call the AI says the 112 line to its end and leaves, and the line stays open for 5 minutes. Only then does the button appear. If they have gone, or rang from an ordinary phone, the screen says to ring them, that a busy line may mean they are talking to 112, and when to call 112 oneself. It never rings anyone by itself, not even their app: that would get in the way of their own call to 112.

**Before this.** The AI says to call 112 and ends the chat. The user gets a notification at once if they switched it on. Three gaps:

- When someone rings the phone number, the alert goes out only after that call has ended.
- A notification makes one sound. It is easy to miss.
- Nothing connects the two. The user has to find the person and ring them.

**The plan, in this order**

1. **Alert during a phone call.** Sarvam's agents can call an HTTPS address in the middle of a call. The AI says "call 112" first, then tells our server, which sends the alert. Our own check after the call stays, in case the AI missed it, and doesn't alert twice.
2. **One press to be together.** The notification opens a screen with one button. After a link or app call, the room stays open for a few minutes, and the button joins it if they are still there. If not, it rings their app. For someone who rang from an ordinary phone, it says to ring them back from the user's own contacts, because we keep only the last four digits.
3. **The user's own Android phone rings,** like a call, also when locked. Needs the user signed in there (M31, step 1).

**Rules, each with a test**

- 112 always comes first. Nothing waits for the alert, and nothing suggests that help is on its way.
- Whoever is in trouble must be able to hang up and dial 112. We never ring them within the first two minutes unless the user presses the button.
- The alert says who, and that they may need help. Never what was said.
- It rings through the user's own quiet hours, unless they switched that off.
- Not a medical or rescue service. The app says so where this is switched on.

**To test:** whether the agent calls the address every time, in several languages, and how long it takes. A few text chats at Sarvam. **Watch out:** handing the call over to the user's phone is possible at Sarvam, but their phone forwards calls to the AI when busy, so the call could come straight back.

## M31: one app, both ways (online; the Android app 0.4.4 can be installed, the iPhone app isn't built)

Asked for on 26 December. In `mobile/`: the website's screens inside the app, sign-in through the phone's browser, rings from another account and for help, and the contact picker. The user tried it on an Android phone on 26 and 27 December. It replaces the split in which one person rings from the website and the other is only rung.

**The idea.** Everyone has the same app and their own account. Anyone can ring anyone they are connected with. The website and the Android app show the same screens. The link is a way back for someone who doesn't want an account or to share a number.

**A call, from then on**

1. Press Call in the app. Their phone rings. They answer, and the two talk. No AI is in it.
2. If they don't answer, are busy or have quiet hours, the AI offers to take a message or to chat. It says first that it is an AI.
3. The one who was rung gets the recap. Each person's recaps, notes, moods and kept things stay their own: the other never sees them.

The AI opening the call in the user's cloned voice stays, for relatives who have no account.

**Online since 26 December, on the server and the website:** steps 1 to 5: sign-in for the app, own hours, connecting two accounts, ringing each other, the AI's message when nobody answers, and the user's own phones ringing for a call or for help. Accounts are for people of 18 or over. The iPhone app isn't built.

**In this order, each useful alone**

1. **Sign up and sign in on Android, with all the screens.** The Android app shows our website inside it, and keeps its own code for what a website can't do: ringing, contacts, notifications. So both are always the same, in all 11 languages, and nothing is written twice. Needs one new package, `react-native-webview`. Google refuses its sign-in page inside such a view, so sign-in opens in the phone's browser and comes back with a code that works once.
2. **Their own hours instead of 9 to 8.** At setup everyone chooses when their phone may ring, any hours, for each day. The form starts with "Any time". Outside them the phone stays silent and the AI takes the message. People without an account can be rung at any time too, since 29 December 2026: some work at night. What suits them is noted by the user, also past midnight, and outside it the app asks first.
3. **Connect two accounts.** An invite, opened and accepted, connects both ways. Accepting is the consent, and either can end it at any time, for good. This is the largest change: people are now rows inside one user's space, and consent, stops, times, recaps and moods all hang on that.
4. **Ring each other directly,** as above.
5. **Invite from contacts.** The user ticks people in the phone's own picker, and the app receives only those. The invite goes out from their own WhatsApp or SMS: we send nothing. Android 17 has such a picker. Google asks new apps to use it for inviting people, and not to read all contacts. Older phones: one person at a time, or the picker in Chrome (M6).
6. **The iPhone app.** Needs Apple's paid account. Until then the website on the Home Screen.

**Rules that stay:** consent before any ring, "stop calling me" for good, the spoken AI disclosure whenever the AI speaks, no mood or chat for anyone under 18, a cloned voice only of oneself. **New tests:** nobody sees the other's notes, an ended connection ends both ways, quiet hours hold on the server, an invite works once.

**Changes a rule in `CLAUDE.md`** (9 AM to 8 PM). Done with step 2.

**To decide:** from what age someone may have their own account. Suggested: 18 for now. Younger people are still reached as today.

## M32: a phone number for everyone (built, in part online)

**Built on 26 December, on our server and the screens.** All of it is off without its own settings. **On 28 December** "Only my people" went online for the owner's number, and a second agent for the shared number was made at Sarvam. The user tried the first with a real call that day. The second answers its own number since that afternoon, and the user tried that with real calls too. **Added on 27 December, switched off:** an alert and Join while someone on the list is on the phone, and access only for accounts the owner names. Join was never tried at Sarvam. Setup: [join.md](../voice-agents/join.md), [shared-line.md](../voice-agents/shared-line.md) and [ring-out.md](../voice-agents/ring-out.md).

- One shared number, "Only my people" (M28, step 2) and the AI ringing an ordinary phone on a press (M14, route B).
- Not built: a number for each user, M28's steps 3 and 4, and forwarding a call to the user.

Asked for on 26 December: every new user gets the same as the owner has. What it costs them is decided later, with a paid plan.

| Way | How it works | Cost |
|---|---|---|
| **One shared number** (first) | The AI sees who is calling and finds whose list they are on. On two lists, it asks who the call is for | Calls only |
| A number each (later, with a paid plan) | As the owner's works today. Strangers can leave a message too | ₹59 for 30 days each, and calls |

Calls cost ₹3.50 for each started minute and ₹0.20 for each 30 seconds on Sarvam's line, before GST.

**With one shared number**

- The greeting names who gets the message before anyone speaks, so nobody leaves one with the wrong person.
- A caller who is on no list is told so, and nothing is kept. That call is still billed.
- Forwarding works for saved people only.
- A daily limit for each account and for all together, from the first day. After it, the AI says to try tomorrow.

**First to settle:** Sarvam keeps recordings of phone calls for at least a day, and we can't switch that off. Until it can be, only made-up callers and the owner's phones may use the number, so it can't open to everyone. Ask Sarvam.

**Needs:** a yes to the cost, and Sarvam's answer. It doesn't depend on M31.

### Switching it on: the plan of 28 December

Everything but a number for each user. The owner has a second number, and that settles a conflict: **Join works only on a number that belongs to one user, and is off on a shared one** (`phone_line.settings`). So:

| Number | Agent at Sarvam | What it does |
|---|---|---|
| 1, the owner's, as today | The live agent, with Join and "closed" added | Answers for the owner, alerts, Join, "Only my people" |
| 2, new | A copy, with "choose", "closed" and "full" | The shared number, for the accounts the owner named |
| 2 as well | A second copy, for ringing out | The AI rings an ordinary phone, after a press. If people mark it as spam, number 1 isn't harmed |

Sarvam routes [one number to one agent](https://docs.sarvam.ai/voice-agents/deploy/telephony/manage-numbers.md). A number from elsewhere works only through a phone provider that Sarvam can connect to; an ordinary SIM can't be used.

**In this order. Each step is useful alone, and a step that fails stays off.**

1. **Alert. On since 28 December, and seen by the user on real calls, in the app and in a browser.** `LINE_ALERTS=1` on Vercel. Nothing changes at Sarvam. It comes in browsers with notifications on, and as a line in our Android app (no new build). From version 0.4.2 a press there opens `/live`, with Join on it once that is on. Older versions open Today. Test 12 in [phone-line-tests.md](phone-line-tests.md).
2. **"Only my people".** **On since 28 December.** Version 7 of the agent did well in Sarvam's text chat. Still to do: one real call in each mode.
3. **Join.** The trial in [join.md](../voice-agents/join.md), on a copy, with two phones. It stays off if the transcript holds your own talk after the transfer, or if "call 112" comes late.
4. **Two lines in our code. Built on 28 December, second line off.** The secret that the agent sends says which line a request is about, each has its own switches, and tests show that nothing from one reaches the other. Tried only with made-up calls.
5. **The shared number.** Number 2 with its own agent, then `SHARED_LINE_ON=1`, in the steps of [shared-line.md](../voice-agents/shared-line.md). Not `LINE_SHARED=1`: that would make the owner's own number the shared one. `/privacy` has to change with it. The owner names accounts on `/numbers`, and each switches it on in Settings.
6. **Ringing out.** The owner decided on 28 December to go ahead (see "Law first" in [phone-line.md](phone-line.md)). The migration and the settings first, then `RING_OUT=1`, and the first call to the owner's own phone.

**Still true:** Sarvam keeps these calls for at least a day. So only the owner, accounts the owner named, and callers who hear it in the greeting. `/privacy` has to say that the recording goes on after Join, before anyone but the owner has it.

## M33: trust and quality (closed)

**Closed by the user on 28 December.** What needs people stays on the list in `docs/checks-with-people.md`: older voices, noise and strong accents, and the texts added since the fluent speakers looked.

New on 26 December. It gathers what no other milestone covers. Built on 26 December: steps 1, 2 and 4, the second try and the test sets of step 3, and the script of step 7. **Scored on 27 December** in the eight newest languages: 69 of 72 clean (88 to 99%), nothing private let through. So 95% is possible but not shown, and the prompts are unchanged. Spoken numbers were right in 55 of 55. With made-up noise 19 of 19 calls passed. Steps 5 and 6 need people: `docs/checks-with-people.md` is the list to follow.

**What the numbers say.** Counted on 26 December, without samples and without reading anything said. The live data is small and mostly our own tests, so it shows a direction, not a result. The ranges are 95% intervals.

| Measure | Result | Range |
|---|---|---|
| Calls from the app in which the two really talked | 4 of 14 | 12 to 55% |
| Calls from the app that ended in a chat with the AI | 8 of 14 | 33 to 79% |
| Spaces that finished setup | 7 of 11 | 35 to 85% |
| Prism reads a made-up reply correctly | 96 to 98%, 11 languages | 93 to 99% |
| Recaps with nothing wrong | 48 to 51 of 57 | 73 to 95% |
| Harmless news held back beside a secret, eight newest languages | 8 of 32 | 13 to 42% |

So understanding a reply is good, and the recap is the weakest part we measure. The aim is real talks, and most calls so far ended with the AI.

**The work, in this order**

1. **A measure of success:** the share of calls in which two people really talked, seen only by the owner, as counts. Every later change is judged by it.
2. **Alerts when something breaks:** a failed call, recap or notification tells the owner, as a count and a kind of error, never words. Today nobody would know.
3. **Better recaps:** 95% clean on conversations that were not used for tuning, and test sets for the eight languages that have none. If a recap breaks off, try once more.
4. **A stop always counts:** in one sentence with an emergency (lost today on calls from the app), and after a person is deleted and added again. That needs their number.
5. **Fluent speakers** check the calls and screens, language by language. Done, says the user on 27 December. Texts added since then need a look.
6. **Real voices:** older people, noise, speakerphone, strong accents. With people who agreed, and nothing kept. So far everything was measured with made-up voices in quiet.
7. **How numbers sound** (M24).

**Costs Sarvam credits:** steps 3, 6 and 7. Ask before each.

## M34: the landing page in the user's language (online)

Asked for on 27 December. Someone who doesn't read English should be able to decide whether to try the app.

**As built:** the whole page in 11 languages, the banner below, and one address for all. Terms, privacy and the README are still in English. Not done yet: a fluent speaker reading the promises and limits, a look on a real phone, and whether Vercel's states are right on Jio and Airtel.

**What was there before.** The language list already stands under "Try it" on the landing page, but it changes only the screens that come after. The page itself is always English: its texts are in `components/landing/words.ts` and in the sections beside it, outside `Screens`.

**What the user sees**

1. A language button at the top of the page, with each language in its own script. The same 11 as the app.
2. The whole page changes at once: headings, the story, the promises, the limits and the buttons.
3. The choice is remembered, and setup and the app open in it.
4. A small banner offers the language that probably suits them. See below.

### The language banner

Asked for on 27 December. On the first visit, a slim banner under the header asks in the suggested language, with English below it: "தமிழில் பார்க்கவா? See this page in Tamil?" Two buttons: **Switch** and **Stay in English**.

**How it picks one language to offer**

1. A language chosen here before: no banner.
2. The browser's own language, if it is one of the 11 and not English. The user set that themselves, so it is the better sign.
3. Otherwise the state that the IP address points to:

| State | Offers |
|---|---|
| Tamil Nadu, Puducherry | Tamil |
| Karnataka | Kannada |
| Kerala | Malayalam |
| Andhra Pradesh, Telangana | Telugu |
| Maharashtra | Marathi |
| Gujarat | Gujarati |
| Punjab | Punjabi |
| Odisha | Odia |
| West Bengal, Tripura | Bengali |
| Uttar Pradesh, Bihar, Madhya Pradesh, Rajasthan, Haryana, Delhi, Uttarakhand, Himachal Pradesh, Jharkhand, Chhattisgarh | Hindi |
| Anywhere else, or unknown | No banner. The language button is still at the top |

**Location is only a guess.** Many people in Bengaluru don't read Kannada, and a phone network or a VPN can point to another state. So the banner also has "Other languages", which opens the full list.

**How it is built.** Vercel adds the country and the region to each request (`x-vercel-ip-country`, `x-vercel-ip-country-region`). **Test** which codes it sends for Indian states, and how often they are right on Jio and Airtel. The page stays static: a tiny endpoint answers only with a language code, never a place, and the banner appears after the page. If the answer is slow or missing, there is no banner.

**Work, in this order**

1. Move every text on the page into one place, with the same shape for each language. A test fails when one is missing.
2. Hindi and Bengali first, then the other eight. Written by hand, whole sentences, no words that show the user's gender.
3. Titles in each script at 360 px and on a wide screen. "Call the ones you miss." is set very large, and Tamil and Malayalam words are long.
4. The title and description in the page's head, and `lang` on the page.
5. The banner, once at least two languages are ready. It offers only a language that is finished.

**Rules, each with a test**

- A promise or a limit says the same in every language. "What doesn't work yet" is never left out.
- The page stays static and fast. Only the chosen language is loaded.
- The page never switches by itself. After either button the banner doesn't come back in that browser.
- The banner covers nothing, moves nothing under a finger, and can be closed with a keyboard.
- Neither the IP address nor the place is saved or logged for this. `/privacy` says that the state is used once, to suggest a language.
- It works with a keyboard, a screen reader and less motion.
- A new language is marked as new until a fluent speaker has read it.

**Stays in English at first:** the terms, the privacy page and the names of Sarvam's products. The page says so beside those links.

**To change with it:** `CLAUDE.md` says that everything outside `Screens` is English, "as on the landing page". M8 and M10 say the same.

**To decide:** one address for all languages (simpler, recommended first), or one each, such as `/hi`, so that a shared link opens in the right language.

**Done when** all 11 are complete, each was looked at on a phone and a wide screen, and a fluent speaker has read the promises and limits.

## M35: a guide and a tour with the elephant (both online)

Asked for on 27 December: a guide page, and an interactive guide in which the elephant goes around and shows how the app works.

**What is there.** `/how-it-works` shows the landing page again. It sells the app, but doesn't explain how to do anything. The elephant already has its poses (`lib/logo-motion.ts`, `components/logo/logo-mark.tsx`), waves on Today and speaks in a bubble on the landing page. The sample chats and the practice call give a tour something safe to show.

### Part 1: the guide page. **Built on 28 December**

At `/guide`, linked from the landing page and Settings. One short section for each question, with a picture of the real screen and a button that opens it:

1. Add someone, and ask if they agree to calls
2. Call them, and what they hear
3. When you can't talk: the chat and the recap
4. Reminders, by voice too
5. Private things, "stop calling me", and what is kept
6. If someone needs help
7. Your voice, and deleting it
8. What doesn't work yet

It works without a space and without a microphone. It is in the languages of the app.

**As built:** one line for each question, which opens with a tap. "What doesn't work yet" is always open. The pictures are drawn with the app's own words and styles instead of screenshots, so they are in all 11 languages and change with the app. Without a space there are no buttons to screens, only "Try it".

### Part 2: the tour. **Built on 28 December**

It shows made-up people instead of the user's own, at `/tour`, so it needs no account. Not tried on a real phone or with a screen reader, and nobody has been watched using it.

1. After setup the elephant asks once: "Shall I show you around?" **Yes** or **Not now**. It can be started again from Settings and the guide.
2. It walks from place to place on the real screens. The thing it means is lit up, the rest is dimmed, and a bubble says one or two short sentences.
3. Six stops: who to call today, the Call button, a sample recap, the calendar and its microphone, a person's page with their consent and good times, and Settings.
4. It ends with a practice call: "Now you try." In that call the user plays both sides, so nobody is rung.
5. **Next**, **Back** and **Skip** are always there. It remembers where it was.

**Rules, each with a test**

- The tour changes nothing. It calls nobody, saves nothing about people and never presses a button for the user.
- It never starts by itself during a call, a ring or an emergency, and it goes away at once if one begins.
- The elephant is the AI. It never stands in for a person.
- With less motion it appears at each stop and doesn't walk. Everything works with a keyboard and a screen reader, and the focus returns to where it was.
- If a stop isn't on the screen, it is left out. The tour never points at nothing.
- No new dependency.

**Work, in this order:** the guide page; the tour with the elephant standing still at each stop; then the walking. The first two are useful alone.

**Later:** the elephant reads the bubbles aloud, short tips on the first visit to a page, and a tour for the person who is called.

**To decide:** the texts, how lively the elephant is, and whether the tour is offered to visitors with the sample space too (recommended: judges see it).

**Done when** someone who has never seen the app adds a person and makes a practice call after the tour, without help. Watch at least three people.

## M36: tell the elephant what to do (first version online)

Asked for on 27 December: a voice helper on the home screen that does things in the app. "Call Mammi" calls her, "put it in my calendar" does that.

**This is not the companion.** `CLAUDE.md` keeps the AI on calls as company, "not an assistant", and that stays. This helper is only for the user, only on their own screens, and knows only a fixed list of tasks.

### What is possible

**Yes, for a fixed list of tasks, with what the app already has.** The calendar does the hard part today: `POST /api/reminders/hear` turns speech into a form, plain code checks it and the user presses Save.

| Way | For | Against |
|---|---|---|
| **A. Sarvam Dictate with a fixed form** (first) | In the app already. Clips up to 30 s, 23 languages, ₹0.50 a minute. Our server keeps no recording | One sentence at a time. It can't ask back by itself |
| **B. Dictate, then Sarvam 105B with tools** | Understands freer sentences and two tasks at once. 105B supports tools and strict JSON | Slower, another model that can be wrong, and it reads names |
| **C. Sarvam Voice Agents in the browser** | A real conversation, spoken both ways. Has a web SDK | Calls are recorded and kept for at least a day, ₹3.50 a minute. Its page doesn't say whether a tool can act inside the browser |

**Recommended:** A now. B only for sentences that A can't place. C only once recording can be switched off.

### How it works

1. The user holds the elephant on Today and speaks: "Call Mammi."
2. Dictate gives the text and fills in one form: the task, the person, the day, the time, the note.
3. **Plain code decides.** It takes only a task on the list and a person the user has. If two people fit, it asks which.
4. A card shows what it understood: "Call Mammi?" One press does it, through the same API as the ordinary button. So consent, calling hours, stops and limits hold by themselves.
5. If it isn't sure, it says so and shows three things one can say.

### First version: easy, because the app can already do it

| The user says | What happens | A press first? |
|---|---|---|
| "Call Mammi" | Opens her card, then starts the usual call. Someone with an account is rung directly | Yes |
| "Remind me to call Nani on Sunday evening" | Fills in the reminder, as in the calendar today | Yes |
| "Who should I call today?" | Shows today's suggestion and why | No |
| "What did Papa say last time?" | Opens his last recap on the screen. Never read aloud, because others may be near | No |
| "I talked to Papa today" | Marks it, as the button does | Yes |
| "Not today" | Puts today's suggestion aside | Yes |
| "Open the calendar", "Show my people" | Goes there | No |
| "What can you do?" | Shows this list, and offers the tour (M35) | No |

Build in this order: reminder and opening pages, then calls, then the rest.

### Later, each with its own go-ahead

| The user says | Why it waits |
|---|---|
| "Move Sunday's call to Monday", "Delete that reminder" | It must find the right entry among several. First in line |
| "Call Mammi at seven, and remind me to ask about her knee" | Two tasks in one sentence. Needs way B |
| "Papa is travelling till Thursday, change our week" | The week-plan agent (M27) has to be good enough first |
| "Tell Mammi I'll be late" | Messages in the user's voice (M27) have to be heard and approved first |
| "Add my friend Asha" | The number has to be typed or picked, and she has to agree herself |
| A spoken answer, and a talk back and forth | Way C, once recording can be switched off |
| "Hey Elefonto", without a press | Would have to listen all the time. The website can't, and it isn't wanted now |
| Asking for the same things by phone | A caller's number can be faked, so it needs another proof that it is the user |

### Never by voice

Saying yes for someone else, lifting a "stop calling me", deleting a person, a voice or the space, changing who is alerted, and spending money. The helper opens the right page, and the user does it there.

**Rules, each with a test**

- Nothing is called, saved or changed without a press. Only looking and opening pages go straight through.
- A model never picks a person's ID or an API. It fills in a form, and code maps it to the fixed list.
- An unknown name is never guessed. A stopped person can't be called this way either.
- If the user says that they or someone else is in danger, the screen shows 112 at once, before anything else.
- The recording isn't kept, and the words aren't logged. `/privacy` says that they go to Sarvam.
- A daily limit through `allow()`. Every task also has its ordinary button, so nobody needs the voice.

**Check before it goes online:** about 20 made-up sentences in each of the 11 languages: every task, similar names, half sentences, two tasks at once, and things that aren't on the list. Tune on one half and report the other. At least 9 of 10 are right or lead to a fair question, and the wrong person is never offered as if it were certain. This costs credits, so ask first.

**To decide**

- Does "Call Mammi" need the press? Recommended: yes. A wrong name would ring a real person. A setting could drop it later for people the user calls often.
- Hold to talk (recommended, as in the calendar) or press once?
- Where it lives: only on Today, or on every page.

**Depends on:** nothing for the first version. The tour (M35) should show it once it is there.

Sources, read on 27 December: Sarvam on [Dictate](https://docs.sarvam.ai/api/api-guides-tutorials/dictate/overview.md), [tools and JSON](https://docs.sarvam.ai/api/token-factory/chat-completions.md) and [Voice Agents](https://docs.sarvam.ai/voice-agents/overview.md). The price and the day of storage for Voice Agents are from M13 and [phone-line.md](phone-line.md).

## M37: keep the words of a chat, for signed-in users (online)

Asked for on 27 December, built on 28 December. It is off until the migration has run and `KEEP_WORDS` and `WORDS_KEY` are set. The lines were scored with the real models in every language.

**Why:** questions and later chats could use more than the recap's few notes.

**What has to be settled first**

**Settled:** told on the page and by the AI, a no that lasts, each line checked like a recap, a key for each user held by the service, 30 days, a year or until deleted, and no AI reads the saved words.
- **The person who was called.** They hear today that a summary goes to the user. Keeping every word is more, so they need to be told in the opening, in 11 languages, and must be able to say no.
- **Private things.** "Don't tell him" has to work on the words too. Today they are never saved, not even marked as private. The safest start keeps only what passed the recap's checks.
- **Under 18, live translation, direct calls and the phone line:** nothing is kept.
- **Where and how long.** Encrypted, for a fixed time, deleted with the call, the person or the account. Never in logs, never sent to an open model.
- **Rules that change:** "Transcripts stay in memory" in `CLAUDE.md`, the privacy page, the terms and the landing page.

**Done when** the called person was told and could refuse, a test shows that nothing private is stored in any language, and deleting really removes it.

## M38: an admin app (two parts online)

Asked for on 27 December. The plan, and what is there, is in [admin-app.md](admin-app.md). `/admin` is online since 28 December. No number was linked there on the live site yet. The second part (costs, one account, health, answers to feedback) went online later that day, tested only with made-up people. The costs count from then on, and were never compared with a bill from Sarvam. What is still to come stands under "Later" there.

**The daily limit is online** since 28 December: two amounts in rupees on `/admin`, for everyone together and for each account. Once one is reached, what costs money and is new stops until midnight in India. Calls that go on, 112, alerts, direct calls and texts don't. It was tested only with made-up people and a made-up database. Until an amount is set nothing changes.

## M39: the elephant answers aloud, and we see how he understands (online)

**State on 28 December:** he speaks, does plain reminders and "not today" by himself with Undo, and hears a yes. Reviewed twice by someone who didn't write it, tested only with made-up answers. A reminder with a note is always asked. Before `TELL_SPEAKS=1`: run `eval_tell.py` for real (it costs credits), listen to him, and try it on real phones. Safari probably won't let him listen without a press, so only the button would be left there.

**Also built on 28 December, tried only with made-up people and made-up answers from Sarvam:** steps 1 to 3 below, and the last few things the two said as a short chat on Today. They need the migration `20261228170000_elephant_counts.sql`, which nobody has run yet. Without it he works as before and nothing is counted. **Step 4 waits** for what the counts show: moving or deleting a reminder, and two tasks in one sentence, aren't built.

Asked for on 28 December. **First, he speaks.** You send him a voice message, and he answers with one, saying what he did.

- **What he says is fixed,** in 11 languages, with only names, days and times filled in, at most ten words: "Done. Sunday at six, call Mammi." No model writes it, so he can't claim something that didn't happen. He speaks after the server has answered, never before.
- **His voice is the one on the phone number,** Roopa, who also speaks on calls in the app (`COMPANION_VOICE` in `sarvam/voice.py`). The user chose this on 28 December.
- **Reminders and "not today"** are done at once when he is certain, with Undo on the screen. If he isn't certain, he asks: "Which Asha?"
- **A call still needs a yes,** because a wrong name would ring a real person. He asks "Call Mammi now?", and saying "yes" is as good as a press.
- **"We talked" keeps its question,** because it can't be taken back.
- **Recaps are never read aloud,** because others may be near. He says "It's on your screen."
- Danger still comes first: 112 on the screen and aloud. A switch in Settings makes him silent.
- **Changes a rule:** "Nothing is called, saved or changed without a press" becomes "nothing that can't be undone".

**Then, see how he works.** M36 works, but nobody can see why he understood something, how often he had to ask, or where he fails. Only the test script shows that, with made-up voices.

**1. A bench for the maker, on `/admin`. Built.** Say or type one sentence and see each step: what Dictate wrote down, the form it filled in, how the person was matched and how sure that is, what the check for danger said, how long each took, and the card that comes out. It has the owner's people, does nothing, and keeps nothing. Dictate only takes sound, so for a typed sentence there is no form and no card, and the page says so.

**2. Counts from real use, for the owner only. Built.** How often he understood at once, asked who was meant, asked for something else, said "I can't do that" or heard nothing, and how often the card was pressed or closed. By language and task, never by user. Never the words, a name or the recording. Language and task are added up apart, and one with fewer than five sentences in four weeks shows as "Others".

**3. "That's wrong" on a card. Built.** One press counts it. A second, separate question asks whether this one sentence may be sent to the maker, shows it first, and is no by default. The names we know are taken out before it is shown. It isn't saved who sent it, though with few users the owner may be able to guess, and it goes after 30 days.

**4. Moving or deleting a reminder, and two tasks in one sentence. Online since 28 December with step 6.** The user asked for it before there were counts.

**5. One elephant everywhere, who listens again. Online since 28 December (`TELL_STAYS=1`).** One button opens him over the page: in the middle of the tabs on a phone, at the bottom right on a computer. After each answer he listens again by himself, until he is closed or nobody has spoken for 8 seconds.

**6. A conversation. Online since 28 December (`TELL_TALKS=1`).**
- They may speak up while he does, and he stops. Only where the browser takes his own voice out of the microphone.
- "No, make it seven" and "Undo that" are about the reminder he has just saved, and are done at once. "At seven" fills in a reminder that is still open.
- "Move my reminder for Nani to seven" and "Delete my reminder for Nani" show a card and wait for a press.
- "Open the calendar and call Mammi" does one after the other, a call last. If the second half isn't something he can do, he takes the sentence as one and asks.
- **Not a live room.** The first idea was the live talk of the calls (LiveKit). One sentence at a time keeps his fixed lines, the check for danger before anything is done, and the rules that are tested already.

**Changes a rule:** "never keep or log the recording or the words" stays for steps 1 and 2. Step 3 has an exception for a sentence that the user chose to send, and `/privacy` says so.

**Order:** the spoken answer, then step 1, because it is useful alone and touches no one's data.

**Still to do:** steps 5 and 6 on a real phone with real people, and in Safari. The user switched them on before that. **Decided on 28 December:** the limit stays at 30 sentences a day for each person.

**7. A live talk. Built and switched on on 29 December (`TELL_LIVE`). He replaces what is described above: that has no screen any more.** Before, he needed a sentence to fit a pattern, took one at a time, and forgot most of the talk. Now a room is open while he listens, Sarvam 105B understands and uses his tools, and plain code and Prism decide what may happen. He can be interrupted, corrected in the middle, asked for two things at once and spoken to in another language. He says "Done" only once the database has it, and refuses to pester or trick someone.

**Still to check:** a real phone with the loudspeaker on, a noisy room, and the languages that were never tried by voice.

## M40: one chat for each person (steps 1 to 3 online)

**State on 28 December:** the chat view, typed texts through the link and texts between two connected accounts are online, and tested only with made-up people on a made-up database. Texts are locked with the user's key and stay until their owner deletes them. Prism was scored on typed answers, also in Latin letters: 317 of 318. Still to do: one text between two real phones, and fluent speakers reading the new words. Open: the elephant's own chat (step 4). Reporting a text was built on 31 December.

Asked for on 28 December: messages should look like a chat that goes both ways, with text too, and the AI puts its recaps in it. Today a person's page has messages, recaps, kept things and the thread in separate places.

**What it looks like.** One conversation for each person, newest at the bottom, with one line to type or speak in.

| In the chat | Who sees it |
|---|---|
| Text, typed or spoken | Both |
| A message in your own voice, after you heard it | Both |
| "You talked", with the day | Both |
| Their answer | Both |
| **The AI's recap,** as a card with "Only you see this" | **Only you** |

**The recap must never be in their view.** It holds a mood, what to ask next and what the AI noticed about them. So the chat is two views: what was sent is shared, and what the AI wrote is not.

**How it works for whom**

- **Both have an account:** a real chat in both apps, with a notification that says who, never what.
- **They have no account:** they get the link, as today. The page shows this one message and a way to answer by voice or text. Their answer lands in your chat.

**Rules**

- No AI reads or suggests a text between two people, as no AI is in their calls. Answers that come by the link are still checked for a stop and an emergency.
- A yes of its own from each of the two, once: many were connected before there were texts. Whoever read of writing in the invite has said it with that. 18 or over, never after a stop. Either can end the connection, which stops texts both ways at once and takes back both yeses. Every screen that makes an invite says so above its button. Nothing tells someone that the other one waits for their yes, so whoever waits reads where the other one finds it. Reporting a text isn't built.
- Each account has its own copy (two rows, as with calls), so nobody reads the other one's space. Deleting takes away your copy, and the screen says so.
- Locked in the database like kept words, never logged, and kept until their owner deletes them.
- No "read", "delivered" or "typing". Outside someone's hours there is no notification, and the sender isn't told. Today shows who wrote until their chat was on the screen.
- `/privacy`, `/terms`, the guide and "nothing said between you two is kept" have to change with it.

**In this order:** 1. the chat view with what exists already: messages in your voice, answers, recap cards, "you talked". 2. Text through the link, both ways. 3. Text between two accounts, with notifications. 4. The elephant's own chat, where voice messages to him and his answers stand (M39).

**Behind a switch, off by default.** Step 1 stores nothing new, so it is the safe one before the deadline.

**Decided on 28 December:** texts stay until their owner deletes them. A link still ends after 7 days.

## M42: told when they are free, and brought in (on the test site, tried on real calls)

Asked for on 30 December. At a time that the user set, the AI rings, asks whether they are free to talk with the user, and tells the user. One press puts the two together. If the user doesn't come, the AI keeps them company as before. The design with everything that can happen: [2026-12-30-set-time-calls-that-bring-you-in-design.md](superpowers/specs/2026-12-30-set-time-calls-that-bring-you-in-design.md). The agent's side: [voice-agents/bring-in.md](../voice-agents/bring-in.md).

1. **Three older faults,** found while planning: done.
2. **The call that brings the user in,** on their own phone or in the app: built. In the app it worked on a real call on 31 December. On the own phone the notice came, but nobody has been put through yet.
3. **The same notice for calls by link:** built with made-up services, off without `FREE_NOTICE=1`. When somebody opens a link and says yes, the user's other browsers and Android phones say so, and a press opens the page of that call. The page says every four seconds that it is in front of the user, and then there is no notice. Whatever comes of the call, the notice changes to that.
4. **Joining again after a reload or in another tab:** built. The address of the page has the call's ID behind the `#`, never its key: the server gives that only to whoever is signed in as the user who made the call. This needs no setting.

**Left as it is:** once the two talk, nobody can come back into the call after a reload. The page then says that they talked. And whoever closes the page and has no notifications finds the call again only by its address, not on Today.

## M41: a family call (on the test site, tried there)

Asked for on 28 December. One link brings up to 12 people into a call, and each hears and reads the others in their own language.

**The pages**

1. **Starting it:** "Family call" in Circles, one line on Today (`/people/family`), and a button on each circle's page (30 December), where its owner finds the open call again on every device. The user says which language they speak and gets one link to send. Nobody is rung. The page shows who has come. Under it is "Go into the call".
2. **Coming in:** `/family#<code>`, without an account or the app. It starts in the browser's language. An English browser says nothing about what someone speaks, so there they have to choose. The page says who invites and what the AI does. Then come their name and one tick: 18 or over, and an AI hears and translates. Without the microphone they can still listen and read.
3. **In the call:** a label the whole time that an AI translates, or that they talk directly and why. Everyone keeps their place on the screen. What is said stands in the reader's language, the newest line largest, and a tap shows the original. Buttons: say that again, mute, more, leave, and "Without the AI". Under "More" are the size of the letters, the language, and who is here. Only for whoever made the link: the link again, taking someone out, bringing the AI back after somebody has sent it away, and ending it for all.
4. **112** covers everything until it is closed. Then a red line with the number stays.

**Choices**

- One of the 12 places is kept for whoever made the link, so 11 guests at most. If more press at the same moment, those who came last go out again, and their page says that every place is taken.
- One language for speaking, hearing and reading. Two would be right for someone who speaks Hindi and reads only English, but it is one more question at the door for everyone else.
- Whose own voice is played is worked out in one place, `plays` in `web/lib/family/room.ts`. In doubt it is the person's own voice, so that nobody is silent.
- A screen reader doesn't call out the lines, because it would talk over the voices that say the same. They can be read at any time.
- A press on "Come in" starts a silent player for every voice there can be. Some phones let a page play only what was started in a press, and people come in later.
- The lines are only in the page. They go when the language is changed or the page is closed.

### M41, the AI and the server

**How it works.** One job in the worker for the whole call, because LiveKit's plan runs five. Saaras hears each person in their own language. Each sentence goes into all the other languages with one request to Sarvam 105B, plain code compares the facts (below), and Prism checks the meaning. Bulbul speaks it in each language, with a stock voice of its own for each speaker. People with the same language hear each other directly, and that costs nothing.

**What Sarvam's limits allow** (for the whole account, a minute: 105B 40 requests, Prism 120, speech 150)

| | Needs per sentence | So at most |
|---|---|---|
| 105B | 1, however many languages | about 30 sentences a minute |
| Prism | 2: danger, and meaning | 45, more if only danger is checked |
| Speech | 1 for each other language | 120 spoken: 60 sentences with 3 languages, 24 with 6, **12 with 11** |

People who take turns say about 10 to 12 sentences a minute. So up to six languages have room to spare, and **twelve people in eleven languages are at the limit**: if they talk fast or over each other, some of it is only written. With several family calls at once, or other calls beside them, a larger plan is needed (200 or 1,000 speech requests a minute).

**If it doesn't fit:** first a sentence is only written, then the AI says that it can't translate for a moment, and everyone hears everyone directly. It comes back by itself. Never a silence without a word.

**Cost, an estimate at list prices:** half an hour of lively talk is about ₹90 with four people in three languages and ₹350 with twelve in eleven. So an account has two such calls a day and everyone together five (`FAMILY_CALLS_A_DAY`).

**The facts of a sentence** (`core/facts.py`). Times, dates and amounts were compared before. Now also "not", names, relatives, days, units, halves, and what goes with what: which dose in the morning and which at night, who comes on which day. There are three answers. A clear contradiction is never heard. Where something is there on one side only, Prism is asked about just that fact, and its silence is a no. Everything else goes on as before. A word that isn't known never counts against a translation. If it can't be heard, 105B's place is taken once by the other translator, then whoever spoke is asked again. What it can't see: a name that isn't on its list of about 350, between two Indian languages; which thing goes to whom ("the milk to Ravi"); and a verb that means something else.

**How soon it is heard.** Saaras waits half a second before it ends a sentence, 105B takes about a second, Prism half a second, and the voice a second or more for a whole sentence. So the voice is asked for in pieces and heard from the first one on. A sentence that has ended while they go on is translated at once. All of it waits for Saaras' final words and for every check.

**Tried and dropped:** translating in the half second of silence in which Saaras waits. In the simulation its last word came too late for that, so it doubled the requests to 105B and saved nothing. If Saaras writes faster than we guessed, it is worth another look (it is in commit 27412c4).

**Not done on purpose:** speaking before Saaras' words are final. In a long story without a pause that would save several seconds, but nobody has measured how often Saaras changes words that it has already written.

**What was tried and dropped:** one track for each pair of speaker and language. Twelve people would be 120 tracks. In a test 63 of them failed, and the job stood still for 1.6 seconds at a time.

**To do before it is switched on:** one real sentence through Bulbul's sound in pieces, `supabase db push` (table `family_calls`), `FAMILY_CALL=1` for the API and the worker, and one call with real people. A twelfth live connection to Saaras has never been tried: here the live connections were bridged.

## M43: the long-call alert, on real phones (next, built, switched off)

Decided by the user on 30 December: it is developed further and tested on the live site. The Android app opens the live site, and a test app would need Google's key and a build of its own. What is built is in [PROGRESS.md](../PROGRESS.md), and the list of what to try on two phones in [mobile/README.md](../mobile/README.md).

1. **The code gets to the live site.** None of it is on `main` yet. It comes with everything else on `develop`, which stays switched off there until its own settings are set.
2. **The migrations** that the live database doesn't have yet, `long_calls` among them, before that code goes online.
3. **`LONG_CALLS=1`** on Vercel, for the live site only then. Until an app with the alert is out, `/admin` can hide it.
4. **An app with the alert,** built with the profile `phone-long-calls` and given only to the user's own two phones. The download that everyone gets stays as it is.
5. **Trying it** with made-up calls between the user's own phones, first with 2 minutes in place of 20. That needs a build and a server setting of its own, because both sides have the same times.
6. **Then the decision** whether 20 and 45 minutes are right, and whether everyone gets this app.

Each of the steps 1 to 4 changes something live, so each needs the user's yes.

## M44: buying minutes, with Razorpay (on hold)

Put on hold by the user on 30 December, to be picked up later. The code is built and tested with a made-up Razorpay, and has never spoken to the real one. Minutes are counted without it (`PHONE_MONEY=1` on the test site), but nobody can buy any.

When it is picked up, the ten steps in [phone-money.md](phone-money.md#what-the-owner-has-to-do) are the order: prices, an accountant and somebody who knows telecom law, an account at Razorpay in test mode, its key and webhook on the test site, one purchase and one refund there, and only then the live key.

## M45: signed-in spaces that nobody uses any more. **Built on 31 December, on the test site only**

A space without an account goes after three days. One with a Google account never went by itself. The user wants unused ones deleted too, with what still hangs on them, so that voices, chats and connections of people who are long gone don't stay with us. They decided: after three months, with reminders 15 and 7 days before.

1. **Told first.** `/privacy` promised that a kept space stays until its owner deletes it. So the three months count only from the day on which the app said it, once on Today or in setup. In Settings it always stands. Whoever never came back since is never deleted by itself; `/admin` shows how many those are, and what becomes of them is the user's decision.
2. **Use** is anything a signed-in browser or phone app asks for, so also picking up in the phone app.
3. **Never:** the owner, whoever may use the phone line, or someone with a call at a set time or a reminder still to come, paid minutes, or a phone that watches for long calls. A reminder that began long ago and repeats holds nothing back, because it rings nobody.
4. **Reminders** go to browsers and Android phones that have notifications on. We send no emails, so nobody else is reached: the weak point, stronger with three months than with twelve. An email would need a sending service and a change of `/privacy`.
5. **How:** by `forget_everything`, as "Delete everything" does: the copied voice at Sarvam first. At most 20 a day, once a day at 11 in India. If no account at all was used for a week, nothing is deleted.
6. **Dangling things:** copied voices at Sarvam that no row speaks of any more. Counted by hand on 31 December over both databases: two voices, one of each site, none left over. Nothing looks for them by itself, because the two sites share one Sarvam account, so one of them alone would take the other's voices for left over.

**On the live site** it needs the migration, the setting `UNUSED_SPACES=1`, and Vercel's timer, which runs only there: on the test site the daily run has to be asked for by hand.

## Order

**Before the deadline (29 December):**

1. Share button for the call link, and wording that doesn't suggest a phone will ring. **Built.**
2. M11, real times. It corrects a wrong assumption. **Built.**
3. M8, landing page. **Built.**
4. M10, English. **Built.**
5. M10, Bengali. **Built.**
6. 28 December: demo video, final checks and submission text. No new features after this.

**Asked for on 25 December, in this order, one at a time with a go-ahead between them:**

1. M10, the other eight languages, the language list and the Settings page. **Built.**
2. M16 part 1, recaps in the user's language.
3. M16 part 2, live translation.
4. M9, Google sign-in.

**Agreed on 26 December, for the 26th and 27th, one at a time:**

1. Times and numbers in live translation. **Built.**
2. M9, Google sign-in. **Built.**
3. M17 and M18 together: the calendar with reminders by voice, and "This month", on one page. **Built.**
4. M19, a letter from home, with Document AI. **Built.**
5. If there is time: try `sarvam-105b-conversations` for the AI's side of the chat, and switch only if it scores at least as well.

Whatever isn't finished and checked by the end of 27 December stays off for the submission.

**Added on 26 December:** M21, M22 and M23, put online together.

**All open work, merged on 26 December into five milestones.** The order goes by impact and by what depends on what, not by date.

| Order | Milestone | Also holds |
|---|---|---|
| 1 | **M30** Someone needs help, first | |
| 2 | **M33** Trust and quality | M24 |
| 3 | **M31** One app, both ways | M29 decluttering, M6 contacts, the rest of M20, M25 |
| 4 | **M27** Family together | Messages in the user's voice, circles, the week plan, M26 |
| 5 | **M32** The phone line for everyone | The rest of M15, M28, M13, M14 |

M33 can run beside the others. The iPhone app comes last in M31, and ringing ordinary phones last in M32.

**Added on 27 December, planned and not started.** Not ranked with the parts below. Suggested order:

| Order | Milestone | Why there | Effort, 1 to 5 |
|---|---|---|---|
| 1 | **M34** The landing page in 11 languages | The first thing anyone sees. The texts are the work, not the code | 2 |
| 2 | **M35** The guide and the tour | The guide page first. The tour can follow alone | 3 |
| 3 | **M36** Tell the elephant what to do | Its first version reuses what the calendar has. It needs a check in 11 languages | 3 |
| 4 | **M38** An admin app | Before the phone line opens to people the maker doesn't know | 4 |
| 5 | **M37** Keep the words of a chat | Changes what called people are promised, so it needs the most care | 4 |
| 6 | **M39** The elephant answers aloud | Added on 28 December. He says what he did, then we see where he can get better | 3 |
| 7 | **M40** One chat for each person | Added on 28 December. It brings together what is spread over four places today | 4 |
| 8 | **M42** Set-time calls that bring you in | Added on 30 December. Two people talk, in place of one and an AI | 4 |

**How the parts were ranked.** Each got 1 to 5 for new things people can do, for quality and safety, and for how many users it helps. The scores are a judgment, not a measurement. Impact is the mean of the first two, times the third. To see how much the scores matter, the ranking was repeated 20,000 times, each score moved by up to 1 and the weights between 30 and 70%.

| Part | Milestone | Impact, of 100 | Effort, 1 to 5 | Place in 8 of 10 runs |
|---|---|---|---|---|
| The Android app with every screen, sign-up, decluttered | M31 | 90 | 4 | 1 to 3 |
| Two accounts connect and ring each other | M31 | 90 | 5 | 1 to 3 |
| Help first | M30 | 64 | 2 | 2 to 7 |
| Checks with fluent speakers and real voices | M33 | 60 | 2 | 3 to 8 |
| Own calling hours | M31 | 60 | 2 | 3 to 8 |
| Messages in the user's own voice | M27 | 56 | 3 | 3 to 9 |
| Better recaps | M33 | 50 | 2 | 4 to 10 |
| Error alerts and a success measure | M33 | 50 | 2 | 4 to 10 |
| A phone number for everyone | M32 | 42 | 4 | 5 to 12 |
| Invites from contacts | M31 | 40 | 2 | 6 to 12 |
| Circles and the week plan | M27 | 36 | 4 | 7 to 13 |
| The iPhone app | M31 | 28 | 4 | 10 to 14 |
| The AI rings ordinary phones | M32 | 24 | 5 | 11 to 15 |
| Only my people reach the AI | M32 | 20 | 2 | 12 to 15 |
| Memory card, "Miss you" page | M27, M31 | 18 | 1 | 12 to 15 |

Only the first two places are clear. Places 3 to 8 are too close to call.

## How a real person is reached

Today the user sends the call link themselves, and the person opens it in a browser. The link works for an hour. Nothing makes their phone ring.

| Option | What it takes | Drawback |
|---|---|---|
| Share the link by WhatsApp or SMS from the phone's own share menu | A button (built) | They still have to tap it |
| Notifications from the website | The person sets it up once. An iPhone needs the site on its Home Screen | Hard for older relatives |
| A real phone call (M14) | A paid number from Sarvam or a provider such as Plivo, and keeping Indian calls inside India. LiveKit's own numbers are US only | Costs money, and phone sound is harder to understand |

## Later

Only with a go-ahead, in this order:

1. Family messages are now part of M27.
2. Sarvam Translate is now M16.

## Folders

```
app.config.json      the product name, in one place
web/                 Next.js app: my screens and the relative's call page
backend/src/elefonto/
  core/              rules, state machine, templates (no network)
  sarvam/            cloning, Prism, recap
  api/               FastAPI
  worker/            LiveKit agent
backend/tests/       safety tests and scripted conversations
scripts/             M0 risk test
supabase/            migrations
docs/                this plan
```

Folders appear when their first real code does.

## Three biggest risks

1. **Prism is cautious in Indian languages.** Sarvam reports only about 38% of Indian-language answers reach 0.9 probability. One high threshold would make the app ask again constantly and return `not_sure` for most moods. Plan: a threshold per question, tuned on the scripted conversations. Stop and emergency trigger at a low probability; connecting and sharing need a high one.
2. **Delay and cold starts.** 105B thinks before replying by default: Sarvam measured 8.9 s to first word, against 0.3 s with reasoning off. We turn it off. LiveKit's free plan also stops idle workers, adding 10 to 20 s to the first call, so we start the worker when the link opens, before the button is pressed.
3. **Credits and beta cloning.** New accounts get ₹100. A 10-minute companion call costs roughly ₹15 (estimate), so about six full calls. A public demo needs a top-up and a limit on calls per visitor. Cloning is in beta, which is why M0 comes first.

## Where the docs differ from the brief

| Brief | Docs |
|---|---|
| `sarvamai>=0.1.37` | Cloning needs 0.1.37, but `decisions.create` needs **0.1.43**. Current is 0.1.52. |
| `sarvam-105b` for conversation | Reasoning is on by default and must be set to `"none"`. There is also `sarvam-105b-conversations`, for live dialogue. M1 compares both. |
| `bulbul:v4-flash` | Needs a full persona ID such as `simran_hi_conversation`. With none set, the LiveKit plugin uses an English voice, even for Hindi. |
| Prism yes/no and choice | Yes/no is called `noul`. Thresholds apply to the probability, not the `confidence` field. `criteria` is documented for yes/no too, but had no effect when we tested it, so the definition goes in `instructions`. |
| Clip of 10 to 15 s | Confirmed. Under 5 s is rejected. |
| Hindi opening | Write it in Devanagari and pass `hi-IN`. Romanised Hindi without a language code is rejected. |
| Consent before cloning | Sarvam's consent box is in its dashboard. The API pages I read show no consent field, so our own check is the safeguard. |
| `saaras:v4` | Confirmed. For mixed Hindi and English, the docs recommend `hi-IN` with `mode="codemix"`. |

## Noted for later

Written down on 28 December, at the user's wish. Not before the hackathon entry is in.

- **A "missed call" notice in the Android app** for the person who was called. It needs a new build of the app.
- **The elephant's own chat** (M40, step 4). Reporting a text, its open point, was built on 31 December 2026.
- **Payments, pausing an account, and messages to all users** on `/admin` (M38).
- **The price of Sarvam's latest TTS model.** Until `LATEST_TTS_PRICE` is set on the website and the worker, the costs on `/admin` leave it out and say so.
- **The footer's links to X, LinkedIn and YouTube** still lead to those sites' home pages. The user knows, and leaves them for now.
