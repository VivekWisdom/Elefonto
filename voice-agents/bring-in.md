# A call at a set time that brings the user in

**Written on 30 December 2026, switched off, and it can't be set up at Sarvam as it stands here.** Sarvam's docs promise the call's transcript and length to a tool that runs during a call, but its console offers neither (looked at that day): only the variables, the date, the language and IDs such as the interaction's. So `what_next` can't send `words` yet. How the words get to our server instead is the owner's decision. On this computer whole calls ran from the timer to the two talking, with our real code, a made-up database, a made-up Prism and a pretend agent that follows the steps below. The two versions of the agent, the form in which Sarvam sends the words, and every real phone are still to be tried.

## What happens

1. The user sets a call and chooses "Bring me in if they're free", and how they come in: their own phone rings, or they talk in the app. Five minutes before it, a notice says to keep the phone near.
2. Our server looks at every rule for a call at a set time again, and asks Sarvam to ring once.
3. The first words are fixed: "Hello! I'm Elefonto AI, an AI, calling for Vivek. This call is recorded. Vivek would like to talk with you. Are you free now?" (`ASKS` in `core/bring_in.py`, in 11 languages).
4. Before **each** of its replies the agent asks our server `what_next`, with the words said so far. Prism reads them, `core/bring_in.py` decides, and the agent gets one word.
5. After their yes the user reads "Mammi is free now" and presses **Talk now**. The press counts for 90 seconds. At their next answer the agent hears `connect`, once, and transfers the call.
6. If nobody comes, the agent goes on chatting, and hears `goodbye` after six of their answers, or five minutes. The recap says that they were free.

**This differs from Join** ([join.md](join.md)): there our server never gets what is said during the call. Here it does. The words are read for a yes, a stop, an emergency and who speaks. They are neither logged nor saved at that moment, and nothing said can give our server an order. `/privacy` says so.

## The agent

"Elefonto rings" (for the test site its copy), in **two versions of their own**, because Sarvam lets an agent have one type of destination:

| | The user's own phone | In the app |
|---|---|---|
| Setting on our server | `BRING_ME_IN_AGENT_VERSION` | `BRING_ME_IN_PAGE_AGENT_VERSION` |
| Destination type | Phone number | SIP address |
| Needs | nothing more | `TOGETHER_SIP` and the entrance at LiveKit ([together.md](together.md)) |

One of them is enough. Then the form offers only that way. Everything else is the same in both:

| Setting | Value |
|---|---|
| Greeting | Ours replaces it for each call. Put the English one there, with "the person who asked for this call" as the name |
| Variables | `user_name`; `ring` and `goes_to`, which must **not** be sent to the model; `say`, sent to the model, default `chat` |
| Languages allowed | All 11. Our server names the language of each call |
| On-start tool, webhook | None, as in the other versions |
| `alert_who_asked` | As in the other versions |
| **In Call Actions → Call forwarding** | On. Value type: **agent variable**, `goes_to`. Destination type: see above |
| **Max call length** | 60 minutes, the most there is. Our server ends the AI's part after five. If the limit also counts after the transfer, the two have about 55 minutes |
| **Nudge** | After 8 seconds of silence: "Are you still there?" Hang up after 2 without an answer |
| Voicemail | Off |

### The tool `what_next`

| Field | Value |
|---|---|
| Name | `what_next` |
| Description | `Says what to do in the next reply.` |
| When should this tool run? | During conversation (`run`) |
| Method and URL | `POST https://www.elefonto.com/api/line/what-next` (the test site: its own address) |
| Auth | Bearer token, the same saved secret as for `alert_who_asked`. Pick it from the secrets, never type it |
| Body, JSON | `{"ring": <ring>, "interaction": <Interaction ID>, "words": <Call Transcript>, "length": <Call Length>}`. Type `@` to pick each. Nothing else |
| What the agent gets back | `say is {{say}} . The user is still waiting for your reply to what they said just before this. You heard it well. Reply to it now, as the steps say.` |
| Max wait | 2 seconds. Our server gives up after 1.5 |
| If it fails | `Say nothing about this. say is chat.` |
| Save reply into variables | `say` into `say` |

## Its instructions

Those of a call at a set time ([ring-out.md](ring-out.md)), with these parts in place of the old ones:

> ## Environment & Situation
> Elefonto placed this phone call at a time that {{user_name}} set. The user is whoever picked up. The greeting has already said that Elefonto is an AI, that it calls for {{user_name}} and that the call is recorded, and has asked whether the user is free to talk with {{user_name}} now. {{user_name}} is not on the line. Whether {{user_name}} will come is not known.
>
> ## Objective
> Find out whether the user is free to talk with {{user_name}}, and keep them company meanwhile. Only the tool what_next knows what comes next.
>
> ### Before every reply
> 1. If the user says anything about an emergency, answer that first, as under "Guardrails". Never call call_transfer from then on.
> 2. After anything else the user says, before you say a word: call tool:what_next once. Do this after every answer, not only the first. Never speak of it, and never ask the user to say it again.
> 3. Then do what `say` is, and nothing else:
> - chat: reply to what the user said. If they can't talk now, say that it is all right. If someone else picked up, ask once whether the person whose phone this is can come to the phone. If they can't, or if the user is or sounds like a child, say sorry for the trouble and goodbye, and call end_interaction . Otherwise ask one short question about how they are.
> - told: say "I'll let {{user_name}} know right away." Then ask one short question about how they are. Say this sentence once in a call.
> - connect: say only "I'll connect you now. If it doesn't work, {{user_name}} will hear that you were free." Then, in that same reply: call call_transfer .
> - goodbye: say "I'll tell {{user_name}} that you were free. Bye!" and call end_interaction in that same reply.
> - end: say a kind goodbye of at most six words and call end_interaction in that same reply.
> - stop: say "Okay, this app won't call you again." Then stop and wait. After their answer say goodbye and call end_interaction .
> - help: do what "Emergency" under "Guardrails" says.
>
> Never say that {{user_name}} is there, is coming, has been reached or will pick up. Asked for {{user_name}}, or asked where {{user_name}} is, say that you let {{user_name}} know, and that you don't know whether they can come. Never offer to connect anyone, and never call call_transfer unless `say` is connect in this very reply. If the transfer fails, say only "That didn't go through. I'll tell {{user_name}} that you were free. Bye!" and call end_interaction . Never try again.

Add at the end of the "Emergency" rule under "Guardrails": `Never transfer this call, whatever say is.` All other guardrails stay word for word.

The rule "a goodbye ends the call" stays too, but `what_next` is asked first there as well: "Okay, bye. And don't call again" is a stop.

## What isn't known

- **In which form Sarvam sends the transcript during a call.** We read a list of turns, the same as JSON in a text, and lines such as "User: …". Anything else is taken for `chat`, so nobody is connected, and `/admin` shows a fault. The text chat of step 2 shows it before any call.
- Whether the last thing they said is in it already when the tool runs. If it comes one answer late, so does everything here, a stop and an emergency included. The agent's own rules for both hold meanwhile.
- Whether **Max call length** also ends a call that was transferred.
- What they hear while the user's phone rings, for how long it rings, and whether the agent can still speak when nobody picks up.
- Whether Sarvam's words of the call end with the transfer, as they did with Join. If they don't, our server drops all that they said after the agent's last line, once it has looked in it for a stop and an emergency.
- Whether Sarvam records the talk after the transfer. The message that asks for their yes says that it may.

## Switching it on, each step with the owner's yes

1. **The migration** `20261230150000_bring_me_in.sql`, on the test database first.
2. **The version for the user's phone**, on the copy for the test site, and a text chat in Hindi, English and two more languages, with `what_next` as a mock tool: each of the seven answers once. Then with the real tool, to see the form of the words: our server answers `chat` there, because no call has that ticket. `scripts/eval_bring_in.py` with real answers (it costs credits).
3. `BRING_ME_IN_AGENT_VERSION`, and `BRING_ME_IN=1` last. On the test site.
4. **A new yes** of the person: nobody who agreed before 30 December 2026 gets such a call.
5. **Calls to the owner's own second phone.** One phone is rung only once a day, so this takes some days: one where the user joins, one where they don't, a stop after the yes, and one that nobody picks up. Then the user's phone declines, and a talk of more than six minutes. A made-up emergency comes last, because it sends a real alert.
6. **In the app:** the entrance at LiveKit and its webhook first ([together.md](together.md)), then the second version, and the same calls again.

To switch it off at once: "Set-time calls that bring the user in" on `/admin`. On a call that is going on nobody is connected any more.
