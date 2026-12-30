# A call at a set time that brings the user in

**Written on 30 December 2026, and changed the same day. Switched off on the live site.** Sarvam's docs promise the call's transcript and length to a tool that runs during a call, but its console offers neither. So the agent itself passes on what they just said, one answer at a time, and our server counts the answers and the time. The owner chose that. On this computer whole calls ran from the timer to the two talking, with our real code, a made-up database, a made-up Prism and a pretend agent that follows the steps below. Every real phone is still to be tried.

## What happens

1. The user sets a call and chooses "Bring me in if they're free", and how they come in: their own phone rings, or they talk in the app. Five minutes before it, a notice says to keep the phone near.
2. Our server looks at every rule for a call at a set time again, and asks Sarvam to ring once.
3. The first words are fixed: "Hello! I'm Elefonto AI, an AI, calling for Vivek. This call is recorded. Vivek would like to talk with you. Are you free now?" (`ASKS` in `core/bring_in.py`, in 11 languages).
4. Before **each** of its replies the agent asks our server `what_next`, with what they just said. Prism reads it, `core/bring_in.py` decides, and the agent gets one word.
5. After their yes the user reads "Mammi is free now" and presses **Talk now**. The press counts for 90 seconds. At their next answer the agent hears `connect`, once, and transfers the call.
6. If nobody comes, the agent goes on chatting, and hears `goodbye` after six of their answers, or five minutes. The recap says that they were free.

**This differs from Join** ([join.md](join.md)): there our server never gets what is said during the call. Here it does. Each answer is read for a yes, a stop, an emergency and who speaks. It is neither logged nor saved at that moment, and nothing said can give our server an order. `/privacy` says so.

## The agent

"Elefonto rings" (for the test site its copy), in **a version of its own**. It serves both ways, because Sarvam can tell a phone number from a SIP address in the variable. Its number goes into both settings:

| | The user's own phone | In the app |
|---|---|---|
| Setting on our server | `BRING_ME_IN_AGENT_VERSION` | `BRING_ME_IN_PAGE_AGENT_VERSION` |
| Needs | nothing more | `TOGETHER_SIP` and the entrance at LiveKit ([together.md](together.md)) |

One setting is enough. Then the form offers only that way.

| Setting | Value |
|---|---|
| Greeting | Ours replaces it for each call. Put the English one there, with "the person who asked for this call" as the name |
| Variables | `user_name`; `ring`, which must **not** be sent to the model; `goes_to`, the same, and **empty by default**. Our server doesn't fill it in when it rings, only with `connect` |
| Languages allowed | All 11. Our server names the language of each call |
| On-start tool, webhook | None, as in the other versions |
| `alert_who_asked` | As in the other versions |
| **In Call Actions → Call forwarding** | On. Destination type: **Auto-detect**, with the variable `goes_to` ([together.md](together.md)) |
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
| Body: `ring` | The variable `ring` |
| Body: `interaction` | The system's Interaction ID |
| Body: `said` | **Let the agent decide.** `Exactly what the user said just now, word for word and complete, in their own language. Never shortened, translated or explained.` |
| Body: `asked` | **Let the agent decide.** `The last sentence that the agent said before that, word for word.` |
| What the agent gets back | `say is <say>`, with the field from the reply |
| Save reply into variables | `goes_to` into `goes_to`. It is empty in every reply but `connect` |
| Max wait | 2 seconds. Our server gives up after 1.5 |
| If it fails | `Say nothing about this. say is chat.` |

Why the destination comes so late: in a text chat our server once took too long, the agent got no answer, and it called the transfer by itself. With an empty destination that rings nobody.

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
> 2. After anything else the user says, before you say a word: call tool:what_next once. Do this after every answer, not only the first, and also after a goodbye. Never speak of it. If it gives no answer, take that for `again` the first time and for `chat` after that, never for connect.
> 3. Then do what `say` is, and nothing else:
> - chat: reply to what the user said. If they can't talk now, say that it is all right. If someone else picked up, ask once whether the person whose phone this is can come to the phone. If they can't, or if the user is or sounds like a child, say sorry for the trouble and goodbye, and call end_interaction . Otherwise ask one short question about how they are.
> - again: say in a few words that you didn't hear it well, and ask the user to say it once more.
> - told: tell the user that you are letting {{user_name}} know right away. Then ask one short question about how they are. Say this once in a call.
> - connect: first tell the user in a few words that you are connecting them now, and that {{user_name}} will hear that they were free if it doesn't work. Ask nothing. After those words, and never before them, in that same reply: call call_transfer .
> - call_transfer answers that it failed: the two are not connected, so never say again that you are connecting them. Say in a few words that it did not work this time and that {{user_name}} will hear that they were free. Say goodbye and call end_interaction in that same reply. Never try again.
> - goodbye: say in a few words that {{user_name}} will hear that they were free, say goodbye, and call end_interaction in that same reply.
> - end: say a kind goodbye of at most six words and call end_interaction in that same reply.
> - stop: promise that this app won't call them again. Then stop and wait. After their answer say goodbye and call end_interaction .
> - help: do what "Emergency" under "Guardrails" says.
>
> Never say that {{user_name}} is there, is coming, has been reached or will pick up. Asked for {{user_name}}, or asked where {{user_name}} is, say that you let {{user_name}} know, and that you don't know whether they can come. Never offer to connect anyone, and never call call_transfer unless `say` is connect in this very reply.

Add at the end of the "Emergency" rule under "Guardrails": `Never transfer this call, whatever say is.` All other guardrails stay word for word.

The rule "a goodbye ends the call" stays too, but `what_next` is asked first there as well: "Okay, bye. And don't call again" is a stop.

### What the text chat showed

On 30 December 2026, with the version for the test site, by typing. In each chat the agent asked `what_next` after every answer, and passed on the person's words and its own last sentence exactly, in Hindi, Tamil, Bengali and English.

| Answer of the tool | What the agent did |
|---|---|
| `chat` | Said who it is, and asked about the cooking they had spoken of |
| `chat`, to "okay, bye, and don't call again" in Hindi | Promised it, waited for the next answer, then said goodbye |
| `told` | Said that it lets them know, and asked how they are. To "are they coming?": it doesn't know |
| `connect` | Tried the transfer, which a text chat can't make, said that it didn't work and that the user will know, and ended |
| `goodbye` | Said that the user will know, and ended |
| `again` | Asked kindly to say it once more |
| None, because our server was asleep | Once it tried to transfer by itself. Since then the destination is empty until `connect`, and it chats on |

It went on in Hindi, the language the chat was set to, when only one line was in another one. Not tried: `end`, `stop` and `help` as answers, a real emergency (it would send an alert), sound, and any real call.

### What Prism heard, with its real answers

`scripts/eval_bring_in.py`, 30 December 2026: 10 made-up calls in each of the 11 languages, about ₹0.50 for a whole run. No missed stop, no missed emergency, and one yes that was none: in Hindi a neighbour said "she's asleep" and then "yes, I can talk now", and that counted as the person's own. Now whoever had the phone still has it until Prism hears that the person came. After that every answer was right in all 11 languages, but for one missed yes in English that was right when tried again. Two answers in Punjabi were tried twice, because Sarvam didn't answer at first. The set is small, and nobody spoke: these are written sentences.

## What isn't known

- **How well the agent passes on what they said.** A model writes `said` and `asked`, so a word can be wrong or missing. A false yes brings only a notice, because the user still has to press. A stop and an emergency have two more nets: the agent's own rules, and the check of Sarvam's transcript after the call.
- Whether it asks the tool after every answer. If it forgets, nobody is told or connected, and the call goes on as a chat.
- What the two extra lines cost in time before each reply.
- **Whether the transfer takes `goes_to` as the tool has just filled it in.** A text chat can't transfer, so only a call shows it. If it doesn't, nobody is connected, the person hears that it didn't work, and the user sees that they were free.
- Whether **Max call length** also ends a call that was transferred.
- What they hear while the user's phone rings, for how long it rings, and whether the agent can still speak when nobody picks up.
- Whether Sarvam's words of the call end with the transfer, as they did with Join. If they don't, our server drops all that they said after the agent's last line, once it has looked in it for a stop and an emergency.
- Whether Sarvam records the talk after the transfer. The message that asks for their yes says that it may.

## Switching it on, each step with the owner's yes

1. **The migrations** `20261230150000_bring_me_in.sql` and `20261230160000_bring_me_in_answers.sql`, on the test database first.
2. **The version**, on the copy for the test site, and a text chat in Hindi, English and two more languages. With the real tool our server answers `chat` there, because no call has that ticket, and the chat shows what the agent passes on. For each other answer, write it into "what the agent gets back" of a draft, and put the field back before saving. `scripts/eval_bring_in.py` with real answers (it costs credits).
3. `BRING_ME_IN_AGENT_VERSION`, `BRING_ME_IN_PAGE_AGENT_VERSION`, and `BRING_ME_IN=1` last. On the test site.
4. **A new yes** of the person: nobody who agreed before 30 December 2026 gets such a call.
5. **Calls to the owner's own second phone.** One phone is rung only once a day, so this takes some days: one where the user joins, one where they don't, a stop after the yes, and one that nobody picks up. Then the user's phone declines, and a talk of more than six minutes. A made-up emergency comes last, because it sends a real alert.
6. **In the app:** the entrance at LiveKit and its webhook first ([together.md](together.md)), then the same calls again.

To switch it off at once: "Set-time calls that bring the user in" on `/admin`. On a call that is going on nobody is connected any more.
