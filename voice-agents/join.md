# Join: the agent puts the caller through to you

**On trial on the owner's own number since the evening of 28 December.** The copy at Sarvam is called "Elefonto join trial", and `LINE_JOINS=1` is set on Vercel. On real calls with made-up news:

- The transfer worked. The owner's phone showed the rented number, and the two heard each other.
- Sarvam's transcript ended with "I'll try to connect you", so nothing of the talk that followed can reach a recap.
- An emergency before the press, and one after it, got "call 112" at once and no transfer.
- Not tried: news and an emergency in one breath, an emergency during the pause (step 6), a declined transfer, and one that nobody picks up.

It is only for the owner's own line, never for the shared number. If you have both, set this up only on the agent of your own number: our server always answers `no` to the other one.

## What happens

1. Someone on your list rings and the AI answers. With `LINE_ALERTS=1` you get a notification at once: "They're on the phone with the AI now." It opens `/live`.
2. You press **Put them through to me**. Our server only notes the time. It rings nobody.
3. After each thing the caller says, and before it replies, the agent asks our server, `POST /api/line/join`. It hears `yes` once, and only for the call you pressed for. While two calls from that number are going on, both hear `no`: one of them may have faked it.
4. The agent says one short line and transfers the call to your number. That number is set at Sarvam. Our server never has it.

If anything is unclear or fails, our server says `no` and the AI goes on talking. After an emergency it says `no` too, because the caller was told to hang up and call 112. It knows of the emergency only from the alert that `alert_someone` caused, so this doesn't hold if the agent never called that tool, or if the database failed at that moment and the alert was only sent, not saved. That is why the instructions below forbid it as well.

## Set it up on a copy of the agent

Never on the live agent first. In Sarvam's list of agents, the menu behind a row has **Clone**: it copies one committed version with its tools and the secret they use.

### 1. Variables

| Name | Default | Sent to the model |
|---|---|---|
| `connect` | `no` | Yes |

### 2. The tool `can_connect`

| Field | Value |
|---|---|
| Name | `can_connect` |
| Description | `Says whether the person this phone belongs to wants to be put through right now.` |
| When should this tool run? | During conversation (`run`) |
| Method and URL | `POST https://www.elefonto.com/api/line/join` |
| Auth | Bearer token, the same saved secret as the on-start tool (`LINE_HOOK_SECRET`). Pick it from the secrets, never type it |
| Body, JSON | `{"phone": <User Identifier>}`. Type `@` to pick it. Nothing else, and never the transcript. Only a call that the AI places to bring the user in sends it, with a tool of its own ([bring-in.md](bring-in.md)) |
| What the agent gets back | `connect is {{connect}} . The user is still waiting for your reply to what they said just before this. You heard it well. Reply to it now, as the steps say.` Pick the field from the reply by `@`, or check after saving that it became one |
| Max wait | 2 seconds, not more. Someone may be asking for help in that pause. Our server gives up after 1.5, and the agent asks again after the next message |
| If it fails | `Say nothing about this. connect is no.` |
| Save reply into variables | `connect` into `connect` |

Press **Test**: it should answer `{"connect": "no"}`.

### 3. The transfer

**Settings → In Call Actions → Call forwarding**: on. **Destination type**: phone number. **Value type**: static value. **Forward to**: your own number with +91. Type it only at Sarvam, never here. Sarvam doesn't keep the switch without a number, and "Call Transfer" under Tools → System tools stays off until then. Commit the version afterwards. A number rented from Sarvam needs nothing more.

### 4. Instructions

Add this after "Steps in mode chat". Insert `can_connect` in step 2 with `@`, and delete the words "with <parameters>" that Sarvam adds. Everywhere else the plain name is enough:

> ### Putting the user through
> {{user_name}} may want to join this call. Only the tool can_connect knows.
> 1. If the user says anything about an emergency, answer that first, and do not call can_connect in that reply or later in this call.
> 2. After anything else the user says, before you say a word: Call tool:can_connect once. Do this after every message, every piece of news and every answer, not only the first. Never speak of it.
> 3. If connect is no, reply to what the user said, as in the steps of this mode. Never ask them to say it again.
> 4. If connect is yes, say only "I'll try to connect you to {{user_name}} now." Ask nothing. Then, in that same reply: call call_transfer .
> 5. If the transfer fails, say only "That didn't go through. I'll tell {{user_name}} you called." Then stop and wait, and go on with the steps of this mode. Never try again in this call.
> Never offer to connect anyone, and never say that {{user_name}} will pick up, is there or is free. If the user asks to be connected, say that you will tell {{user_name}} . Asking for this is not a goodbye. Call can_connect first, as always. That reply never calls end_interaction. Then stop and wait.
> Never call can_connect or call_transfer in mode closed, or in a reply that says goodbye, that answers a request to stop calling, or that is about an emergency. After an emergency, never call either of them again in this call: the user has to hang up and call 112.

Add this at the end of the "Emergency" rule under "Guardrails":

> Never transfer this call, even if connect is yes.

In a mode that takes no message (`closed`, `full`) the agent never calls either tool.

## What the text chats showed

On 28 December, on the copy, with the real tool, which always answered `no`:

- With "reply first, then ask" the agent asked first anyway. Then it told the caller of a technical problem or asked them to say it again, and after the second message it didn't ask at all. So now it asks first, before it speaks.
- With that order it was right in one chat in Hindi and one in English: it asked once after each message, said nothing about it, replied to what was said, and didn't ask after the goodbye. Asked to be put through, it said it would tell them and stayed on the line.
- Not tried: a `yes`, a transfer, a stop, an emergency, and mode `message`. In the chat the field `message` seems to be ignored, because it is the default, and our server's answer for an unknown caller counts instead.
- The price of this order: every reply waits for our server, 2 seconds at most.

## The trial

You need two phones: yours, and one whose number is saved on a made-up person's page.

1. **Text chat.** Tell the owner before: a made-up emergency there sends a real alert. Make `can_connect` a mock tool that answers `{"connect": "no"}`, then `{"connect": "yes"}`. Check that it runs once in a reply and never after a goodbye, a stop or an emergency. A transfer can't run in the chat.
2. **A test call to your phone**, with the mock on `yes`. Sarvam fills in the caller's number only on incoming calls, so the real tool would say `no` here.
3. **An incoming call.** Put the real tool back. Set `LINE_ALERTS=1` and `LINE_JOINS=1`, and give the rented number to the copy for a few minutes. Ring it from the second phone, open the notification and press the button. Say something, so that the agent asks.
4. The same again, but decline the transferred call, then let it ring out, then with your phone off.
5. The same again with an emergency: once before you press, and once after. The AI has to say 112, and must not transfer.
6. **An emergency during the pause.** Say a message, and at once, while the AI is still silent and asks our server, say an emergency. "Call 112" must come at once and in full. Do it with the button pressed too, so that the emergency meets "I'll try to connect you". If 112 comes late, or the transfer goes on, don't use Join.
7. Give the number back to the live agent and take `LINE_JOINS` out again. Move the change to the live agent only if every step worked. Then [instructions.md](instructions.md) has to change with it, word for word.

## Watch for

- **The call can come back to the AI.** Your phone forwards a declined call to the rented number, and the transferred call is one too. Then the caller, or Sarvam's own number, reaches the AI again as a new call. Your press doesn't count for that call, so it can't go round and round. Ways out: transfer to another phone, or switch forwarding off while you test.
- **It is one-way.** Sarvam writes that the agent is off the call once it has forwarded it. It can't come back to take a message, and nobody checks for "stop calling me" or an emergency from then on.
- **The recording goes on.** Sarvam's page says that it also captures the part after the transfer. So your own talk is recorded and kept for a day. The greeting told the caller that the call is recorded. The privacy page has to say this before anyone but the owner can use it.
- **Numbers can be faked.** The notification names whoever's number it shows. You hear who it is only when you talk.
- **It waits for them to speak.** The agent asks only once they have said something, so someone who talks for long is put through late. The question can also make the line quiet for up to 2 seconds, and we don't know if the agent listens then.
- **Cost:** ₹0.40 for each 30 seconds after the transfer, and no agent minutes ([prices](https://docs.sarvam.ai/voice-agents/pricing.md)).

## What Sarvam's pages don't say

Read on 27 December 2026: [transfers](https://docs.sarvam.ai/voice-agents/build/tools/call-transfer.md), [API tools](https://docs.sarvam.ai/voice-agents/build/tools/https-tool.md), [variables](https://docs.sarvam.ai/voice-agents/build/variables-personalization.md).

- What the caller hears while your phone rings, and for how long it rings.
- How the agent learns that a transfer failed. The page says to plan what it says then, but the prices say it is off the call by then. If it can't speak any more, the caller hears nothing from step 5.
- Whether a call that your phone forwards to the AI counts as answered.
- When the finished call is posted to `/api/line/done`: at the transfer, or after your talk. So for 45 seconds after the agent was told, `/live` says that your phone should ring, even if the call is reported as over. If it is posted only after your talk, `/live` says "That didn't go through" while you are talking.
- Whether the number it forwards to comes back to us with the finished call. We read only `mode`, `user_name`, `choices` and `for_whom` from it, and log and keep none.
- Whether the longest call of 5 minutes also ends a transferred one.
- Whether an API tool may run in the same reply as spoken words and a transfer. `alert_someone` does run after words.
