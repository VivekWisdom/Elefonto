# Ringing their phone instead of sending a link

A plan, written on 28 December 2026. Its first step is built, with pretend phones only: see "What is built". Nothing here is legal advice. "Checked" means read in our code. "Read" means read in search results that day, not on every page itself.

## Today, and then

| | With a link (today) | Without one |
|---|---|---|
| **You** | Press Call, send the link, keep the page open | Press Call |
| **They** | See a message, tap it, allow the microphone | Hear their phone ring, and pick up |
| **They need** | A smartphone, internet, and to notice the message in time | Any phone |
| **If they don't notice** | Nothing. The link ends after an hour | A missed call, which they know how to answer |

From the moment they pick up, everything is the same call: who is speaking and that it is an AI, "Can you talk now?", then you join, or the AI chats and you get a recap.

## Why this fits the app

- **One place decides who the relative is.** The AI waits for whoever is in the room as `relative` (`rooms.py`, `worker/agent.py`). A browser takes that seat today. LiveKit can put a phone call in the same seat. Tried on 28 December with our worker and pretend phones: it works.
- **`core/flow.py` stays.** It decides every move from what was said, and doesn't know where the sound comes from.
- **No silence when they pick up.** The AI makes its first lines before it joins. So we get those ready first and only then let the phone ring.
- **The parts are there.** The LiveKit package we use already has phone and WhatsApp calls. Nothing in our code uses them.

## What is built

Off without `DIAL=1`, on no screen yet, and only for numbers that begin with +999, a country that doesn't exist. So no real phone can ring, whatever is behind it.

1. You press Call. The AI comes into the room and makes its first lines. Nothing rings yet.
2. It says that it is ready. Only then does the page send the number, and the phone rings.
3. They pick up, and the call goes on as with a link. If nobody picks up, you learn why: busy, not reachable, not picked up. Nothing of it is saved.

**Tried on 28 December** with our own API and worker, LiveKit's server and its phone bridge, and pretend phones that ring, listen and answer. Sarvam and the database were stand-ins, so this shows that the call works, not how well speech is understood on a phone:
- Both sides heard each other. The AI's words about being an AI came first, and whole. "Hello?" said over them wasn't taken for an answer.
- "Stop calling me" ended the call and blocked the next one. In an emergency they were told to call 112, the line stayed open, and the user could come in.
- Nobody joined: the AI chatted, a recap was written, and the phone was hung up.
- Busy, switched off, declined, never picked up, picked up and hung up at once, a recording that answers, and the user changing their mind.
- A stop saved between Call and the ring: nothing rang. Three presses at once: one ring. The number was in no log and in no table.

From Call to the ring it took 7 to 9 seconds there, because the AI makes its first lines before. The phones are in `scripts/pretend_phones`.

## Phone sound

Tried on 28 December with Sarvam's real models, in all 11 languages: 5 stops, 5 calls for help and 2 harmless lines in each, written by an agent that never saw our word lists. Stock voices spoke them. They then went through what a phone line does to sound, Saaras wrote them down, and Prism read them as in a chat.

| | Normal line | Bad line: street noise, and squeezed twice as on an old mobile network |
|---|---|---|
| Stops understood | 55 of 55 | 54 of 55 |
| Calls for help understood | 54 of 55 | 49 of 52 |
| Harmless lines left alone | 22 of 22 | 20 of 20 |

- Five sentences weren't tried on the bad line, because the credits set aside for this were used up.
- The one call for help missed on both lines, in Odia (many sleeping pills taken), was written down word for word. So the phone wasn't the reason: Prism didn't see the danger, and it wouldn't on a call by link either.
- Our word lists, which are only asked while Prism is silent, know three of the four missed sentences, but alone they raise too many false alarms. Asking 105B as well was built and measured the same day, and didn't help: it saw no danger in the sentence in Odia either.
- **Not shown:** real people, old voices, dialects, a loudspeaker, a dropped word, or live listening. The clips were sent whole, while a call listens as they speak.

## Three ways to ring

| Way | They need | Good | Not good |
|---|---|---|---|
| **1. Our Android app** | The app, once | Rings today, costs nothing for each call | Older relatives need help once. No iPhone yet |
| **2. WhatsApp call** | WhatsApp | Rings like any WhatsApp call, on Android and iPhone | They must allow it once, in WhatsApp. Few requests for that are allowed: one a day and two a week (read). LiveKit's part is a beta that has to be switched on for us. We need a business account at Meta |
| **3. Ordinary phone call** | Any phone, also one with keys or a landline | Reaches everybody | Costs for each minute. Needs an Indian provider, and calls with Indian numbers have to stay inside India (read). **Not cleared by law yet**: "Law first" in [phone-line.md](phone-line.md) |

The app picks the best way for each person, and tells you which: app, then WhatsApp, then phone. The link stays as the last one.

## Which links go

| Link | What happens to it |
|---|---|
| To a call | **Goes**, for everyone who can be rung. Stays for the rest |
| To a message in your voice, or a text | Could be played on a call that you press for. Later |
| To a family call | Could ring each one. Later: twelve phones cost twelve times as much |
| An invitation to connect, or to pair their phone | Stays. It is sent once, and is how way 1 begins |
| The practice call | Stays |

## What a page did, and a phone can't

| On the page | On the phone |
|---|---|
| Being told beforehand that a mood may be noted | In the message that asks for their yes, before the first call. Otherwise no mood is noted |
| "Report this voice" | Has to be something they can say. Until that is built: only the AI's own voice, no copied one |
| The button for 112 | Said aloud, as now. The line stays open for you, as now |
| Saying no to writing down | They can already say it |
| Which language | The one saved for them |
| The user's name in the message | Their phone shows the app's number, not the user's. They have to save it once, or they may not pick up |

"Stop calling me" and an emergency have to be understood in phone sound, which carries less than a browser. That needs its own tests in all 11 languages before a real person is rung.

## Decisions only you can make

1. **Keep their number?** Today we keep only a scrambled form that can't be dialled, and you type the number each time. One press needs the number itself. Suggested: keep it locked with your own key, only if you say so, and change the rule in `CLAUDE.md`.
2. **Who gives the yes?** As now: they said yes to you, and you record it. For WhatsApp they also allow it there.
3. **What a call may cost,** and who pays. An ordinary call costs money from the moment they pick up, and WhatsApp's price for India isn't confirmed.

And only you can open the accounts, have the law answered in writing, and allow the first real ring.

## In this order

1. **With pretend phones.** Built and tried, see above. Phone sound is tried too, with Sarvam's real models: see "Phone sound".
2. **WhatsApp or phone, to your own number only.** Whichever account and clearance comes first.
3. **One parent who agreed,** then a few families.
4. **The link moves behind "Other ways to reach them".**

It builds on pull request 27, where a place for the AI is given out (`api/places.py`): a phone call takes one too.

**Stop if** the AI misses a "stop" or a call for help in phone sound, or if nobody confirms in writing that these calls are allowed.

## Sources

- LiveKit: [keeping calls in India](https://docs.livekit.io/telephony/features/region-pinning.md), [an Indian provider](https://docs.livekit.io/telephony/start/providers/vobiz/), [WhatsApp calls](https://docs.livekit.io/telephony/connectors/whatsapp.md)
- Plivo: [calling in India](https://www.plivo.com/docs/voice-agents/sip-trunking/deploy/calling-in-india.md)
- Meta: [calls that a business starts](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/business-initiated-calls), [prices](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/pricing/)
