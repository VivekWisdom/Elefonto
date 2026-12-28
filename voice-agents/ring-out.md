# Elefonto rings an ordinary phone

**Built, switched off, and never tried: no call has been placed. Not cleared to switch on (28 December 2026).** These calls have to be declared to the phone company first, and nobody has confirmed that this was done for our number: "Law first" in [docs/phone-line.md](../docs/phone-line.md). The steps are under "Switching it on" below.

## What has to be true for one call

1. `RING_OUT=1` and all seven settings below are on the server, and the four of the phone line. The user is the owner, or an account that the owner named (`users.phone_access`).
2. The user presses the button on that person's page, for this one call. Nothing else in the code can place one.
3. `why_not_call()` agrees: they said yes, never said stop, and it is 9 to 8 where they live. That counts for the practice person too. They are an adult, and their calls are in Hindi or English. Their yes was to the message that says an AI may ring their ordinary phone, that the user gets a summary and that Sarvam records the call: see "Their yes" below. We know how the last such call went, or they were asked since: see "When we don't know". Someone with an account is never rung this way: they agreed to calls in the app, and the hours they chose there may be any.
4. The user types the number. We keep only a keyed hash and four digits, which can't be dialled. What is typed must match that hash, so a slip can't ring a stranger. It goes to Sarvam in that one request. We never store or log it.
5. The day's one try for this person isn't used (the same day where they live, or less than 12 hours ago, so that a changed time zone gives no second one), and neither is the day's limit (2 for each account, 10 for all, the owner too).

There is never a second try, not even after an error. If Sarvam doesn't answer, the phone may be ringing, so the try counts as used.

## Their yes

- A user who can have phones rung gets a second wording of the message that asks for a yes (`RINGS_PHONE` in `web/lib/to-them.ts`), and only for an adult without an account whose calls are in Hindi or English. The API says so with `asks` in `GET /api/people/{id}/phone-ring`. Everyone else's message is unchanged.
- That yes goes to `/phone-ring/yes`, which sets `people.phone_told_at` beside `consent_at`. It counts only while it isn't older than `consent_at`, so any later yes to links alone ends it.
- No earlier yes counts. The fold "The AI rings their phone" then asks for the new one instead of a number.
- This needs the migration `20261228180000_ring_out_yes.sql`. Without it the server takes ringing out as off, whatever its settings say.

## When we don't know

They may have said "stop" on a call whose outcome never came, whose words came only in part or not at all, or that Prism couldn't check. Ten minutes after it began, their ordinary phone is paused. The page says that we don't know how the call went, never that they asked us to stop. Calls by link go on.

- The pause ends when the user has asked them and saves their yes. That yes has to be newer than the call.
- `phone_rings.checked_at` is set only after the check for a stop, or when they said nothing. Whatever fails on the way leaves it empty, so in doubt the phone is paused.
- If only the recap failed, after the check for a stop, it is paused as well: the two look the same afterwards.
- A real stop is final and an emergency is alerted at once, as before, also when the outcome comes late.

## The agent

A **second** agent, because the first is told that the user called. Copy the first, then change:

| Setting | Value |
|---|---|
| Greeting | Ours replaces it for each call (`opening()` in `core/ring_out.py`). Put the English one there too, with "the person who asked for this call" as the name |
| Variables | `user_name`, and `ring`, which must not be sent to the model |
| On-start tool | None |
| Webhook for finished calls | None. The outcome comes another way, see below. If one is left on by mistake, our server knows by `ring` that the AI placed the call, and doesn't take it for a call to your number |
| `alert_someone` | The same, with one more field in its body: `"ring": <ring>`. The secret of either number works, because the ticket in `ring` alone says whose call it is |
| Settings, **Voicemail** | Its page says that it leaves a message when it meets a voicemail box. Switch it on only if the console takes an empty message, else leave it off. Off, the AI says its opening to the box and hangs up after the silence. Either way a connected voicemail is billed (test) |
| Settings, **Max call length** | 5 minutes |

In its instructions, replace "Environment & Situation", "Objective" and the steps:

> ## Environment & Situation
> Elefonto placed this phone call, because {{user_name}} asked for it. The greeting has already said that Elefonto is an AI and that the call is recorded, and has asked when a talk with {{user_name}} would suit them. Someone else may have picked up the phone.
>
> ## Objective
> Find out when a talk with {{user_name}} would suit them, and take a message if they have one, in as few words as possible.
>
> ## Steps
> 1. They name a time: reply "Okay, I'll tell {{user_name}}. Bye!" and call end_interaction .
> 2. They can't talk, or someone else picked up: say sorry for the trouble and goodbye, and call end_interaction . Never say more about why {{user_name}} asked for the call.
> 3. They ask who is calling: Elefonto, an AI, for {{user_name}}.
> 4. They ask what happens with what they say: {{user_name}} gets a summary.

The greeting doesn't speak of the summary, to stay short. The person knows of it from the message that asked for their yes. Someone else who picks up hears it only if they ask.

Keep every guardrail. For a stop request, say: "Okay, this app won't call you again."

## Settings of our server

`RING_OUT=1`, `RING_OUT_KEY` (from Voice Agents, Settings, API Key), `RING_OUT_ORG`, `RING_OUT_WORKSPACE`, `RING_OUT_AGENT`, `RING_OUT_AGENT_VERSION`, `RING_OUT_CONNECTION` and `RING_OUT_NUMBER` (the number it rings from, with +91). `RING_OUT_CONNECTION` has to belong to that same number.

It can be the second, shared number ([shared-line.md](shared-line.md)). If people mark it as spam, your own number isn't harmed. Someone who rings it back reaches the shared number's agent, which knows them only if the user switched that number on.

Sarvam posts the outcome to `/api/line/rang`. Its page names no signature for these, so each call carries a ticket that only our server can make.

## Compared with Sarvam's page

Read on 28 December 2026: [placing a call](https://docs.sarvam.ai/voice-agents/api/instant-outbound/create.md) and [its outcome](https://docs.sarvam.ai/voice-agents/api/instant-outbound/webhook-payload.md). The address, the header `X-API-Key`, every field of the request and the four outcomes (`connected`, `no_answer`, `busy`, `failed`) are as in our code, and tests hold them. What the pages add or leave open:

- The transcript has only `en_text`, in English, translated if the call was in another language. So "stop calling me" said in Hindi is checked in translation.
- `failed` can mean that their number is on the Do Not Disturb list: the page's own example is "Phone number is registered under TRAI NDNC". Our screen then says only that the call didn't go through.
- Nothing is said about voicemail, or about sending an outcome again if our server didn't take it.

## Switching it on

**Owner** marks what only the owner can do, because it needs their login, their identity or a key. Stop at the first step that fails.

### Before anything else

1. **Owner:** ask Sarvam the question below and wait for a written yes to its first two points.
   > We rent a number from you (Rent from Sarvam) and want to use the API "Create outbound call". Our app rings a family member who agreed to it, once, after a user presses a button for that one call. An AI voice speaks. It is not advertising. TRAI's regulation 4 (Third Amendment, 18 September 2026) wants A2P calls declared to the originating access provider in advance, with the numbers used. 1. Who is that provider for your rented numbers, and who makes the declaration: you, Vobiz or we? 2. Can you confirm in writing that it is recorded for our number, or tell us exactly how to do it? Do we need a registration on DLT as a sender? 3. May such calls come from an 11, 79 or 80 number? 4. What happens if the person's number is on the Do Not Disturb list? 5. Are outcome webhooks of single calls sent again after an error, and what is the outcome when voicemail answers?
2. **Owner:** agree to put the migration `20261228180000_ring_out_yes.sql` on the database, before the code that reads it goes online. The message that asks for a yes is done: see "Their yes" above.

### The agent at Sarvam

Names in bold are from Sarvam's pages, read on 28 December. Its pages describe no button that copies an agent.

3. **Owner:** open **Agents** under **Build** and press **Create from Scratch**. Give it a name of its own, such as "Elefonto rings". Never change the agent that answers.
4. In **Instruction**: the English greeting and the changed instructions from "The agent" above.
5. In **Variables**: press **Add** for `user_name` (default "the person who asked for this call") and for `ring` (default empty). Switch off the toggle that sends `ring` to the model.
6. In **Tools**: only `alert_someone`, with the fields from the [README](README.md) and `"ring"` in its body. **Owner:** pick the saved secret as its bearer token.
7. In **Settings**: voice, eagerness, silence and the rest as in the README, and the two rows from the table above.
8. Press **test agent** and try it by text in Hindi and English: a time, "I'm busy", "who is this?", "don't call me again", and a made-up emergency. **The text chat calls the real tool:** a made-up emergency there sends a real alert, to the owner with the secret of the owner's line. Tell them before.
9. **Commit agent**, next to the version. Note the number of that version. Later changes count only after a new commit and a new `RING_OUT_AGENT_VERSION`.
10. The agent's ID: menu **···**, then **Copy agent ID**. Don't give this agent an inbound number or a campaign.

### The settings on Vercel

11. **Owner:** make a key of its own at Sarvam, under **Settings → API Key**. Nobody else sees it, and it goes nowhere but into Vercel.
12. **Owner:** in Vercel, **Settings → Environment Variables**, for Production, add these. The page never needs to be shown to anyone.

    | Name | Where it comes from |
    |---|---|
    | `RING_OUT_KEY` | Step 11. Mark it as sensitive |
    | `RING_OUT_ORG`, `RING_OUT_WORKSPACE` | The IDs of the organisation and the workspace. Sarvam's pages don't say where the console shows them: ask in step 1 if you can't find them |
    | `RING_OUT_AGENT` | Step 10 |
    | `RING_OUT_AGENT_VERSION` | Step 9, only the digits |
    | `RING_OUT_CONNECTION` | The ID of the connection under **Deploy → Phone Numbers** that the number belongs to. Not described either |
    | `RING_OUT_NUMBER` | The number that was declared, with +91 |
    | `RING_OUT` | `1`. **Add this one last** |

13. The four settings of the phone line have to be there already, and the migrations `20261227094000_shared_line.sql` and `20261228180000_ring_out_yes.sql`. Then deploy, with the owner's yes. On `/admin`, "Ringing ordinary phones" has to be on.

### The first test: only the owner's own phone

14. **Owner:** add a person for yourself: adult, Hindi or English, your own number, no invite, and your own yes to the message that speaks of the phone. Between 9 AM and 8 PM open "The AI rings their phone" on that page, type the number and press "Ring their phone once".
15. Listen: it says first that it is an AI, then that the call is recorded. Try to talk over the opening. Name a time. Within ten minutes the page says that someone picked up, and the note is there.
16. There is one try a day for each person and two for each account, so this takes some days. Each on its own day: don't pick up, decline (does voicemail answer?), "don't call me again" in Hindi (the person's page has to say that they stopped, for good: use a person made for this), a made-up emergency (112 first, then the alert; **don't ring 112**).
17. Only then a relative, who has agreed to the message that speaks of their phone and knows the day.

### Switching it off

- **At once:** `/admin`, "Ringing ordinary phones". It counts within seconds. A call that is already ringing goes on, and its outcome is still taken, because it may hold a stop or a call for help.
- **For good:** take `RING_OUT` out of Vercel and deploy. **Owner:** revoke the key at Sarvam under **Settings → API Key**. The rented number renews by itself until it is released.

## Not proven

- Everything that needs a real call: the request, the outcome and how the greeting sounds.
- Whether the opening can be cut short before the word "AI", as on the incoming line.
- Whether Prism finds a stop said in Hindi in Sarvam's English translation. "Stop calling me" blocks all later calls here, because we dialled the number ourselves.
- What voicemail does: with which outcome it comes back, and whether its words are taken for theirs.
- The new texts were written by hand. No fluent speaker has checked them yet.

## Known gaps

- 9 to 8 counts in the time zone saved for the person. If that is wrong, the phone can ring at night.
