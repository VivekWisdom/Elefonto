# A number people can call

Sarvam Voice Agents answers a phone number when the user can't. Why, and what it can't do: [docs/phone-line.md](../docs/phone-line.md).

Nothing else in the app depends on this folder. Without the settings below, the line doesn't exist.

## How a call flows

1. The agent asks `POST /api/line/start` who is calling. The answer is only `mode` (`chat` or `message`) and the user's first name. With `LINE_ALERTS=1` the user is then told, in the browser and in our Android app, that someone on their list is on the phone.
2. It says the [greeting](greeting.md) and follows the [instructions](instructions.md).
3. If someone describes an emergency, the agent first says to call 112, and then calls `POST /api/line/help`. The user is alerted at once. The live agent has this since version 5: see "The alert during a call".
4. When the call ends, Sarvam posts it, signed, to `POST /api/line/done`. `phone_line.py` checks every reply for a stop or an emergency, writes the recap and drops the transcript. If the alert in step 3 never came, or reached nobody, it is sent now.

## Settings of the agent

| Setting | Value |
|---|---|
| Starting language | Hindi. Allowed: Hindi and English |
| Voice | "Roopa - AI Companion", the voice Elefonto has in the app |
| Variables | `mode`, default `message`. `user_name`, default the user's first name, so that the greeting is right even if our server doesn't answer. It is set at Sarvam, never here |
| On-start tool | `POST https://www.elefonto.com/api/line/start`, bearer token from Sarvam's secret store, body `{"phone": <User Identifier>}`, replies saved into both variables, longest wait 5 seconds. Our server once took longer to wake up, and someone on the list was treated as a stranger: keep the worker's packages out of it (`backend/pyproject.toml`) |
| Longest call | 5 minutes |
| Silence | Ask once after 8 seconds, say goodbye after 10 more, then hang up |
| Eagerness to respond | Patient (`silence_duration_frames` 12) |
| Memory of earlier calls, voicemail check, background sound | Off |
| Call transfer | Off |
| Protect sensitive info | On |
| Webhook | A saved one, so that it is signed: `https://www.elefonto.com/api/line/done` |
| Data kept | 1 day, the shortest for Voice Agents. Public recording links stay off |

Set through Sarvam's MCP server, all but these three, which need Sarvam's console: the bearer token on the two tools, the saved webhook and how long data is kept.

## The alert during a call

On the live agent since 26 December 2026 (version 5). For a new agent, put the server online first (with its migration, `20261227090000_help.sql`), then:

1. In Sarvam's console, open the agent, then **Tools**, and create an API tool (a real one, not a mock).

   | Field | Value |
   |---|---|
   | Name | `alert_someone` |
   | Description | `Alerts the person this phone belongs to that the caller may need help. Use it once, in an emergency, right after telling the caller to hang up and call 112.` |
   | When should this tool run? | During conversation (`run`) |
   | Method and URL | `POST https://www.elefonto.com/api/line/help` |
   | Auth | Bearer token, the same saved secret as the on-start tool (`LINE_HOOK_SECRET`). Pick it from the secrets, never type it |
   | Body, JSON | `{"interaction": <Interaction ID>, "phone": <User Identifier>}`. Type `@` to pick both. They are filled in by Sarvam, not by the model |
   | What the agent gets back | `Say nothing about this. If they are still there, tell them again to hang up and call 112.` |
   | Max wait | 5 seconds |
   | If it fails | `Please hang up and call 112 now.` |
   | Save reply into variables | Nothing |

   Never add the call transcript, or a field that the model fills in. Our server reads only those two fields and ignores the rest, so nothing a caller says can reach a notification.
2. Press **Test**. It should answer `{"ok": true}`, and a test alert reaches the owner's browsers.
3. Switch the tool on for the agent, and copy [instructions.md](instructions.md) into it, below its line.
4. Try it in Sarvam's text chat, in Hindi and English, with made-up emergencies. **Tell the owner before:** the text chat calls the real tools, so each one sends them a real alert, without a name or a number. Check that the words "call 112" come first, that the tool runs once, and that the agent doesn't promise anything. Then do the same on one real call from your own phone.

If Sarvam's assistant writes the tool instead, check the body afterwards: an extra field would send Sarvam's side more than it needs.

## Not on the live agent yet, and switched off

- [shared-line.md](shared-line.md): one number for everyone, also as a second number beside the owner's. "Only my people" in it is on the live agent since 28 December.
- [ring-out.md](ring-out.md): Elefonto rings an ordinary phone when the user presses for it.
- [join.md](join.md): the user presses a button during the call, and the agent puts the caller through.

## Settings of our server

In `.env` and on Vercel, never here: `LINE_USER_ID` (whose line it is), `LINE_HOOK_SECRET` (the agent's bearer token), `LINE_WEBHOOK_SECRET` (shown once by Sarvam when the webhook is saved) and `PHONE_KEY_SECRET` (turns numbers into keys; changing it forgets every saved number). Each secret needs at least 24 characters.

**If the account in `LINE_USER_ID` is deleted with "Delete everything" and made again, it has a new ID, so link the line again:** open `/admin`, press "Link to another account" and type your email, then add your people and their numbers again. A link made there wins over `LINE_USER_ID`. Until then callers hear the agent's own greeting, and nobody gets their message or an alert. `/numbers` then counts "Calls to the phone line that belonged to nobody, or whose message was lost around a link", and the owner of the app is told if they have notifications on.

**After linking the line to another account, change the default of `user_name` at Sarvam to that account's first name.** The agent says the default when our server doesn't answer in time. If it is still the name of an account that had the line earlier, that call counts as one for that account, and its message is saved for nobody. The page asks for this change too, before it links. **Then put the app online again:** a server that read the old link and can't read the new one in time answers for the old account for up to a day, and a new deployment makes all servers forget it.

**The new account isn't the app's admin by itself either.** Without that it has no page `/admin`, isn't told when something breaks, has the daily limits of everyone else, and can't use the shared number or let the AI ring a phone unless an admin names it. The line itself works without it. To make it the admin, set `is_owner` to `true` in Supabase, in the Table Editor: table `users`, the row with your email. Do that only for your own account.

These two are off unless they are `1`:

| Setting | What it does |
|---|---|
| `LINE_ALERTS` | When someone on the user's list rings, the user is told at once, and `/live` shows the call. The agent needs no change. First push the migration `20261228090000_accounts_live_line_club.sql` |
| `LINE_JOINS` | The button on `/live` that puts the caller through. Needs `LINE_ALERTS` and an agent with [join.md](join.md). Only on the owner's own line, and only while that belongs to the account in `LINE_USER_ID`: the phone it rings is set at Sarvam |

**A second number** has its own settings, which all start with `SHARED_LINE_`. Without them there is only the first one, and nothing changes. What they are and how to set them up: "A second number" in [shared-line.md](shared-line.md). Our server tells the two apart only by the secret or the signature that comes with a request.

The shared number and the AI ringing an ordinary phone work only for the owner and for accounts that the owner named (`users.phone_access`). Everyone else sees nothing of them, and no caller is ever matched to them.

## Not proven yet

What only the owner can test, with real phones: [docs/phone-line-tests.md](../docs/phone-line-tests.md).

- Whether the agent calls `alert_someone` every time, in each language. In text chats it did in 2 of 2 emergencies (one written in English, one in Hindi), after the words "call 112", and our server answered in about 0.1 seconds. On one real call it did too. The check after the call covers a miss.
- Whether a caller's own number survives call forwarding with every operator. It did in the one test, on 26 December.
- Whether the transcript arrives in the caller's language or only in English.
- How long after a call the summary appears.
- Sarvam's model could ignore an instruction. Our check after the call can't undo what was said.
