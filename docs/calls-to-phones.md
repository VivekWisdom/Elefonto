# Press Call, and an ordinary phone rings: what is there, and how to switch it on

Written on 30 December 2026. **Off on the live site.** On the test site part 1 is on, and since 30 December two real calls went through it: one ended after the greeting, and in one the two were put through to the page and talked for 34 seconds. The user's own phone, WhatsApp, a missed call and a payment were never tried. Each part works by itself and has its own switch on `/admin`. Only the owner and accounts that the owner named can use it.

| Part | What it does | What it needs | More |
|---|---|---|---|
| **1. Through Sarvam's agent** | Their phone rings, the AI asks, and after a yes they are put through to the page on which the user waits. Or to the user's own phone | A new version of the agent, and an entrance at LiveKit | [together.md](../voice-agents/together.md) |
| **2. Through our own line** | The same through Vobiz and LiveKit, with our own AI: every reply is checked while it is said, and it stays and chats if the user doesn't join | A trunk at Vobiz, and such calls declared there in writing | [without-links.md](without-links.md) |
| **3. WhatsApp** | Their WhatsApp rings | A verified business, a number, an approved message, and Meta's answer about AI | [whatsapp.md](whatsapp.md) |
| **4. A missed call means "call me"** | They ring a number once and hear a busy tone. Today then shows it to the user. It costs them nothing | A number of its own at Vobiz | [missed-calls.md](missed-calls.md) |
| **5. Minutes and payments** | 10 free minutes a month, three plans, limits against misuse | Prices that you decide, and an account at Razorpay | [phone-money.md](phone-money.md) |

The app picks the way by itself: WhatsApp if they allowed it, then Sarvam's agent, then our own line, and a link if nothing can ring (`core/ways.py`). Whoever has an account is still rung in the app. All ways together ring a phone three times a day at most, and a call that nobody could check pauses all of them.

A call that the AI places **at a set time** can also ask whether they are free and bring the user in, with one press. It has a switch and two versions of the agent of its own: [bring-in.md](../voice-agents/bring-in.md).

## The plan, and where it stands

From the owner's list for "press Call, and an ordinary phone rings". "Works" means that it happened on a real phone. Last changed on 1 January 2027.

| Step | Where it stands |
|---|---|
| 1. What the test site needs, and setting it up | **Done** |
| 2. "Talk on my own phone instead" | Ready. Tests 8 and 9 under "Still to try" on `/admin/features` |
| 3. The single calls | Yes, and we talk: **works**, from the page. Open: nobody picks up, declined, phone off, "not now", six minutes, a stop (tests 2 to 5, 7 and 13) |
| 4. How each went: rang, how long, heard, recap, cost | For the one talk: picked up after 6 seconds, connected 14 seconds later, 34 seconds of talk, about ₹4.80. The others follow their calls |
| 5. The entrance at LiveKit | **Done,** in the test project only |
| 6. The same calls from the page | The talk **works**. Open: closing the page (test 6) |
| 7. Asking Sarvam or Vobiz in writing | **Closed** by the owner on 1 January 2027, for good: no message goes to Sarvam or Vobiz. The owner says that the question of declaring these calls is confirmed, and decided to go on with the leg into LiveKit as it is. Neither holds up a step any more. No written answer is in this repo |
| 8. A week with one family | The report is ready: `uv run --project backend scripts/phone_week.py --env .env.staging --account <number>`. Waits for the calls above, and for a family that agreed |
| 9. The live site | The list is ready: [going-live.md](going-live.md). Waits for the owner's yes |
| Meta | How to begin stands in [whatsapp.md](whatsapp.md). Waits for the owner |

## The shortest way to a first real call

Part 1 with the user's **own phone** needs the least: Sarvam puts the call through to a phone number, as it did on real calls on the evening of 28 December for Join.

1. The migrations of 30 December, on the test database, before the code is pushed to `staging`, which goes online by itself: `together`, `missed_calls`, `whatsapp`, `phone_money`, `bring_me_in`.
2. The new version of the agent ([together.md](../voice-agents/together.md)), with a phone number as the destination first. Try it in a text chat.
3. `TOGETHER_AGENT_VERSION`, `TOGETHER_SIP` and `TOGETHER=1`. `TOGETHER_SIP` has to be there, although this first call doesn't use it.
4. Save your own number in Settings, and add a second phone of yours as a person. Save their yes to the message as it is now: an earlier one doesn't speak of being connected. Press Call, then "Talk on my own phone instead".
5. Then the entrance at LiveKit, and the same call from the page.

## What was tried, on one computer

- **Whole calls with a pretend Sarvam and pretend phones,** with our real server, LiveKit's server and its phone bridge: 44 of 44 checks. Four of the calls were made in a real browser, on the site as it is built for the live one: a talk with a reload in the middle, "not now", nobody picks up, and a browser that is closed.
- **Our own line** with the real worker and pretend phones: 45 of 45 checks, also a stop, a call for help, Tamil, and the length that is counted.
- **A made-up day with 100,000 families** (`scripts/busy_phones.py`): up to 3,909 calls at once, the two bills differ by 0 paise once the calls that were never reported are asked for, and nobody was rung after a stop.
- **Every migration in order** on an empty Postgres 16, without the two extensions for timers.

## Not known

- Everything at Sarvam, Vobiz, Meta and Razorpay. Each document has its own list.
- How well a stop and a call for help are understood in the sound of a real phone, with older people.
- Whether GST or telecom law changes what may be sold. Ask an accountant, and somebody who knows that law.
