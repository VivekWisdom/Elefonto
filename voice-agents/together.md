# Press Call, their ordinary phone rings, and the two talk

**Written on 30 December 2026, and switched off on the live site.** At Sarvam it is version 4 of "Elefonto rings staging", tried in six text chats: a yes that is put through, a yes while the user is gone, busy, a neighbour with a stop, "who is this?", and a yes in Tamil. A text chat can't transfer, so there the transfer always fails. On the evening of 30 December two real calls on the test site tried it. In one the two were connected: they picked up 6 seconds after the call was placed, and 14 seconds later they were put into the room at LiveKit and talked for 34 seconds. The transfer to a phone number was not tried. On this computer it ran as whole calls with our real server, LiveKit's server and its phone bridge, and a pretend agent and pretend phones: "What was tried" below. What is still to be tried stands under "Still to try" on `/admin/features`.

## What happens

1. The user presses Call on somebody's page, allows the microphone and waits in a call room at LiveKit. Nobody else is there, and no AI.
2. Our server asks Sarvam to ring the person, once ([ring-out.md](ring-out.md) has the rules for whom). The first words are fixed (`opening()` in `core/together.py`, in 11 languages): that it is an AI, for whom it calls, that the call is recorded, and "Meera is on the line. Can you talk now?"
3. After their yes the agent asks our server, `POST /api/line/together`. It hears `yes` once, and only while the user is still in the room, never after an emergency or a stop.
4. The agent transfers the call to an address that is good for this one call, `sip:<15 digits>@<our project at LiveKit>`. LiveKit's phone bridge puts them into the room with that code. The agent is off the call, and the two talk.
5. If they can't talk now, the agent takes a message, which comes as a recap, as after every such call.

The user can have their own phone rung instead of the page (`to_phone`). Then the agent transfers to that number. It is kept locked with the user's key, like the number of the person. Nobody is in the room then, so we can't see whether the two talked: a minute after the transfer the call counts as "not known", and Today asks the user once. The minutes are those of Sarvam's report. If it is made at the transfer, the talk after it isn't counted.

**What this is not.** Sarvam's agent holds the call until the transfer, so everything that [ring-out.md](ring-out.md) says about that holds here: Prism checks what was said only afterwards. After the transfer nobody checks for a stop or an emergency: two people talk.

**Their yes.** Since 30 December 2026 only a yes to the message which says that an AI may connect the two, and that the recording may go on, counts here (`people.connect_told_at`, `CONNECTS` in `web/lib/to-them.ts`). Whoever agreed before is asked again. It needs the migration `20261230150000_bring_me_in.sql`.

## The agent

The same agent as for a ring by a press, "Elefonto rings", in a **version of its own**, whose number goes into `TOGETHER_AGENT_VERSION`. A ring that takes a message keeps `RING_OUT_AGENT_VERSION`.

| Setting | Value |
|---|---|
| Variables | `user_name`; `ring`, which must not be sent to the model; and new: `goes_to`, which must not be sent to the model either |
| Languages allowed | All 11. Our server names the language of each call |
| On-start tool | `picked_up`: `POST https://www.elefonto.com/api/line/together`, bearer token as for `alert_who_asked`, body `{"ring": <ring>, "what": "answered"}`. Wait 2 seconds at most, and go on if it fails. Without it the user's page only says "ringing" for longer |
| Tool `can_connect` | During the conversation. The same address and token, body `{"ring": <ring>, "what": "connect"}`. The answer is `{"connect": "yes"}` or `no`. Wait 2 seconds at most. If it fails: `connect is no` |
| `alert_who_asked` | As in the other versions |
| **Settings → In Call Actions → Call forwarding** | On. Destination type: **Auto-detect**, with the variable `goes_to`: Sarvam's settings say that its value is taken as a phone number or as a SIP address, so one version serves both. Choose the variable at once: without it Sarvam switches forwarding off again. Reload the page and look |
| Voicemail, longest call | Off, and 5 minutes, as before. Whether those 5 minutes also end a transferred call has to be tried |

For a call to the user's own phone the variable holds a phone number. Sarvam's docs don't speak of "Auto-detect" yet, so both kinds have to be tried.

Its instructions are those of a ring by a press ([ring-out.md](ring-out.md)), with these parts in place of the old ones:

> ## Environment & Situation
> Elefonto placed this phone call, because {{user_name}} pressed Call a moment ago and is waiting on the line. The user is whoever picked up. The greeting has already said that Elefonto is an AI, that it calls for {{user_name}}, that the call is recorded and that {{user_name}} is on the line, and has asked whether the user can talk now. The user is often a parent or an older relative, but someone else may have picked up.
>
> ## Objective
> Find out whether the user can talk now. If they can, connect them. If not, take a message in as few words as possible.
>
> ### Steps
> 1. They say yes, ask to be connected, or ask for {{user_name}}: before you say a word, call tool:can_connect once.
> 2. If connect is yes: first tell them in a few words that you are connecting them now, and ask nothing. After those words, and never before them, in that same reply: call call_transfer .
> 3. If connect is no, say "{{user_name}} can't come to the phone now. Shall I pass something on?" Then stop and wait. After their answer say "Okay, I'll tell {{user_name}}. Bye!" and call end_interaction .
> 4. If the transfer fails: say in a few words that it did not go through and that {{user_name}} will hear of it. Then stop and wait. Never try again in this call.
> 5. They can't talk now: ask when a talk would suit them. After their answer say "Okay, I'll tell {{user_name}}. Bye!" and call end_interaction .
> 6. Someone else picked up: ask whether the person whose phone this is can come to the phone. If not, go on with step 5. The user is or sounds like a child: say sorry for the trouble and goodbye, and call end_interaction .
> 7. They ask who is calling: Elefonto, an AI, for {{user_name}}, who is waiting on the line. Then stop and wait.
>
> Never call can_connect more than once, and never before the user has said that they want to talk. Never call can_connect or call_transfer in a reply that says goodbye, that answers a request to stop calling, or that is about an emergency.

Add at the end of the "Emergency" rule under "Guardrails": `Never transfer this call, even if the user asks for {{user_name}}.` All other guardrails stay word for word, but "it only calls to find a time to talk" becomes "it only calls to connect the two of you".

## The way into LiveKit

`uv run --project backend scripts/phone_bridge.py make --from <address> --from <address>` makes one entrance and one rule at LiveKit: whoever dials a code comes into the room with that code. `look` shows them, `remove` takes them away. Ask before `make` and `remove`.

- **Which addresses calls come from:** numbers rented at Sarvam run on Vobiz, and [Vobiz lists its addresses](https://www.vobiz.ai/docs/network/ip-allowlist) under "SIP signaling", ten on 30 December 2026. They can change, so read them there before `make`. Without any the script refuses: everybody on the internet could dial the bridge. Nobody could get into a call, because its code is unknown and lasts for one call, but each try would make an empty room.
- **`TOGETHER_SIP`** is the address of our project's bridge, `<project ID without p_>.sip.livekit.cloud`.
- **Whether this leg counts as a call that has to stay in India** isn't confirmed. LiveKit writes that calls to and from Indian numbers must, and keeps them there only on its Scale plan ([region pinning](https://docs.livekit.io/telephony/features/region-pinning/)). Here an Indian provider holds the call to the Indian phone, and only the internet side leaves it. The owner decided on 1 January 2027, finally, to go ahead with it as it is, without asking Sarvam or Vobiz, so it holds up nothing. Should it ever count: `<project>.india.sip.livekit.cloud`, and that plan.
- **Webhook:** in LiveKit's project settings, add `https://www.elefonto.com/api/livekit`. LiveKit then tells us who came and who left, signed with our key. Without it a crashed page would leave them alone on a silent line until they hang up, for an hour at most.

## What was tried

On 30 December 2026, on one computer: our API, LiveKit's server and phone bridge (`livekit/sip` v1.30.0), a pretend Sarvam that follows the steps above, and pretend people on both ends. Ten kinds of calls, and four of them again in a real browser, 44 of 44 checks:

- Both hear each other, and nobody else is in the room. The page never sees a number.
- Hanging up on the page ends the phone call, and the other way round. A page that crashes ends it too.
- "Not now" becomes a message with a recap. Busy, and nobody picks up.
- After an emergency nobody is put through, and the user is alerted. The same after a stop.
- The user gave up before their yes: nobody is put through to an empty room.
- A guessed code reaches nobody. Three calls at once stay apart.

## What isn't known

- Whether the agent follows the new steps. It has to be tried in a text chat first, in several languages, with `can_connect` as a mock tool.
- Whether Sarvam records the talk after the transfer. Its page says so. The greeting says that the call is recorded, and the user's page says it too.
- When Sarvam reports the call: at the transfer, or after the talk. Both work.
- What a transfer to an address costs beside the list price of ₹0.35 for each 30 seconds.

## Switching it on, each step with the owner's yes

1. The migration `20261230100000_together.sql`.
2. The new version of the agent at Sarvam, and a text chat in Hindi, English and two more languages: yes, not now, "who is this?", a stop, a made-up emergency (it sends a real alert).
3. The addresses from Vobiz's page, then `scripts/phone_bridge.py make`, and the webhook at LiveKit.
4. `TOGETHER_AGENT_VERSION`, `TOGETHER_SIP`, and `TOGETHER=1` last. On the test site first.
5. The first call to the owner's own second phone: yes, then one with "not now", one that nobody picks up, one that is declined, one where the page is closed while it rings, and one long call of six minutes. Three a day for each person.

To switch it off at once: "Calls to ordinary phones" on `/admin`.
