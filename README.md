# Elefonto

Call the ones you miss.

You send someone you love a call link. When they open it, an AI says hello first, in a copy of your voice. If you're both free, it connects you and the AI leaves. If you're busy, an AI companion keeps them company, takes a message, and sends you a recap so that your next call is easy. If you speak different languages, the AI can stay and translate. The aim is more real conversations between people, not more minutes with an AI.

Built for the Sarvam Year-End Hackathon, "Call Family More" track.

**Try it:** https://www.elefonto.com. You don't need to sign in: your space is private to your browser and is deleted after three days. Sign in with Google to keep it and open it on your other devices. A practice person is included, and you can play both sides.

**In two minutes, with no account and no microphone:** https://www.elefonto.com/try. Press "Call Mammi" and a made-up Mammi, played by an AI voice, picks up. Join her, or let the AI keep her company and read the recap. Nobody is called.

**Watch the film:** https://youtu.be/hVW6iLc7sJg (2 min 28 s).

<p>
  <img src="docs/screens/today.jpg" width="200" alt="Today: Call Mammi, it's been 6 days.">
  <img src="docs/screens/call.jpg" width="200" alt="A call: Mammi is free now. Join? 22 seconds left.">
  <img src="docs/screens/recap.jpg" width="200" alt="A recap: her mood, that she made carrot halwa, what to ask next time and a good time to call.">
</p>

Real screens of the app, with made-up people: Today, a call that waits for you to join, and a recap.

## For the judges

| Your question | Our answer | See for yourself |
|---|---|---|
| **Does it work?** | Online since 25 December and now in 11 languages, from the first ring to the recap. | [/try](https://www.elefonto.com/try) works for everybody, also when all live lines are full. Results are under [Tests](#tests), and what doesn't work is [listed too](#what-doesnt-work-yet). |
| **Is Sarvam at its heart?** | Every model runs on Sarvam, eleven of its products in all. Saaras hears, Prism decides what a reply means, 105B talks, and Bulbul and Voice Cloning speak. | [What each one does](#what-each-sarvam-product-does), and `backend/src/elefonto/sarvam/` |
| **Is it useful?** | It takes away what stops a call: "is this a good time?", "we have nothing to say", "I forgot". If you're busy, they still have company and you get their news. | The recap at the end of [/try](https://www.elefonto.com/try) when you press "Not now" |
| **Is it original?** | The AI makes the call happen, and then it leaves. Success is two people talking without it. | Press "Join" on [/try](https://www.elefonto.com/try): the elephant goes, and the line between the two of you stays |
| **Is it polished?** | The app's screens are written by hand in 11 languages, to fit a small phone. The rules that keep people safe are in code, each with a test. | [The film](https://www.elefonto.com/how-it-works.mp4), the [guide](https://www.elefonto.com/guide), and the [rules](#rules-held-in-code) |

## A call, step by step

1. You send the person a link, by WhatsApp or any other app. They open it in a browser, with nothing to install, and hear an opening **in a copy of your voice**. It says straight away that it's an AI.
2. It checks that they're free. If not, it asks for a better time and says goodbye.
3. You get 25 seconds to join.
4. **You join:** the AI says one line and leaves the room. It hears nothing after that. The one exception is live translation, which is on for new people when your languages differ, until you switch it off for someone: the AI tells you both that it stays, keeps nothing, and either of you can send it away.
5. **You don't:** the AI takes over. It's also called Elefonto, has its own voice, and says that it's an AI. It chats, takes messages, and remembers earlier calls. How it talks depends on their age group, and you can have it speak slower or wait longer.
6. You get a recap: mood and the reason for it, what they shared, what to ask next, and a good time to call.

The Today screen then suggests one person to call, and says why. The calendar shows each month: who to call on which day, and when you talked. You can add a reminder by saying "call Mammi on Sunday at six", and keep one thing from a call, or a letter that you photograph. The AI never uses what you keep, except for a line you left ticked for that when you saved it. "This month" puts the best of those lines on one page.

"Who calls whom this week" shares the calls out in a family or among friends, so that they don't all fall on Sunday. Plain code makes the plan from when everyone is free. Once you choose it, your own calls become reminders, and the others' turns show in your calendar in a lighter style. The app contacts nobody in it, and never says whether someone else's call took place.

## What each Sarvam product does

| Product | Job |
|---|---|
| Instant Voice Cloning (beta), part of Sarvam Content Studio and used through its API | The opening, and nothing else. One saved voice for each style: warm, neutral, happy, expressive, sad. |
| Saaras v4 | Live speech to text, Hindi mixed with English. Also checks the text that someone reads aloud before their voice is copied. |
| Prism | Reads every reply for "stop calling me", an emergency, "I'm busy" and more. Checks each note for privacy and truth. Scores mood. |
| Sarvam 105B | The AI's side of the chat, the notes for the recap, and translation. It also writes the question before a call, from recaps. |
| Sarvam Translate | What the person said themselves in a recap, and live translation when 105B fails. |
| Bulbul v4 Flash | The AI's voice. |
| Sarvam Dictate | Writes down a reminder or a moment, and fills in the form. Nothing is saved until you check it. |
| Document AI | Reads a photographed letter or recipe from home. You correct the text, and the photo isn't saved. |
| Cowork (Managed Agents), an agent on Sarvam 105B | Turns a change to the week plan, such as "Kavya is travelling till Thursday", into changes from a fixed list. It sees labels instead of the group's names. Our code checks each change and makes the plan. |
| Voice Agents | Answers a real phone number when the user can't pick up, says that it's an AI, and takes a message. Our code then checks the call and turns it into notes for the user ([how](docs/phone-line.md)). For now it is open to invited accounts only. |
| DeepSeek V4.1 Flash, an open model on Sarvam's Token Factory | Picks the moments for "This month" and gives them a title. |

Every model runs on Sarvam. The open model gets only lines you can already see, and chooses them by number, so it can't make up a memory. Prism checks its title.

## How it's built

```
web (Next.js) --> api (FastAPI) --> Supabase
      |                                ^
      +--> LiveKit room <-- worker (LiveKit Agents) --> Sarvam
```

The call is a plain Python state machine (`backend/src/elefonto/core/flow.py`). Models supply answers. Code decides every move. More in the [plan](docs/plan.md).

## Rules held in code

Each of these has automated tests.

- Every call opens with a fixed line that says it's an AI. No model writes or skips it.
- Nobody real is called without recorded consent. Calls can come at any time. People with their own account can choose hours, and are never rung outside them. For anyone else the user notes what suits them, and the app asks before calling at another time.
- A week plan has only adults who said yes to calls, and changes nothing in the calendar until you choose it.
- A reminder never calls anyone. Someone who said "stop calling me" drops out of the calendar.
- Where calls at set times are switched on, the AI rings only someone who said yes to exactly that, once a day at most, and the user approves every word beforehand. Where such a call can bring the user in, it asks whether they are free, and only one press of the user's connects the two, never after a stop or a call for help. A stop ends them and deletes the number.
- Calling outside the times that suit them needs the user to confirm first.
- "Stop calling me" blocks later calls, and the user can't undo it. Said on the phone line, where nobody can ask whether they meant it, or when we aren't sure enough that we heard it right, it pauses our calls until the user has asked them.
- Every reply is read for a stop request and an emergency. If Prism doesn't answer, Sarvam 105B and word lists in 11 languages look at it instead, and Prism is asked again.
- Private things are dropped before anything is saved. Mood reasons and suggested questions are built only from what is left.
- Under 18, the AI companion never chats and no mood is noted. The app only connects the two people.
- A message in your own voice never guesses if a man or a woman is speaking. If the language needs it, the app asks.
- Mood comes from words, never tone, and only for adults. When unsure, it says "not sure". They are told beforehand, and can refuse.
- You can copy only your own voice: tick a box, then read aloud a short text that says you agree, with three new words each time. The copy is made from that recording and no other. Deleting a voice deletes it at Sarvam too.
- Whoever got a call can report a copied voice. The copy is deleted at once.
- The words of a chat with the AI are kept only for someone who signed in, for 30 days unless they choose otherwise or switch it off. The other person is told first, and can say no and still talk. What they ask to keep private is left out, and so is every line that can't be checked.
- Where the chat is switched on, no AI reads what two people with accounts write to each other. A notification says who wrote, never what. Each has their own locked copy, which stays until they delete it.

## Run it

You need Node 24+, pnpm, Python 3.12+, [uv](https://docs.astral.sh/uv/), the Supabase CLI, and accounts with Sarvam, LiveKit Cloud and Supabase. Calls use Sarvam credits.

```bash
cp .env.example .env            # then add your keys
(cd web && pnpm install)
(cd backend && uv sync)
supabase link && supabase db push
scripts/dev.sh                  # then open http://localhost:3000
```

`scripts/dev.sh --visitor` shows what a new visitor sees on a public link: a private space with sample chats and daily limits, deleted after three days.

## Put it online

The website and API run on Vercel, and the voice worker on LiveKit Cloud. `scripts/deploy.sh` sends the last commit to both. A push to `staging` puts only the website and API on the test site; `scripts/deploy.sh test-worker` updates its worker. Set the keys from `.env.example` there, plus `HOSTED=1`, `OWNER_CODE` and `CRON_SECRET` on Vercel. Never set `LOCAL_OWNER` on a server.

## Tests

```bash
cd backend && uv run pytest                               # rules, no network
uv run --project backend scripts/live_calls.py            # 20 real calls with synthetic people
uv run --project backend scripts/eval_prism.py            # Prism on labelled replies
uv run --project backend scripts/eval_recap.py            # recaps: privacy, mood, notes
uv run --project backend scripts/eval_tell.py             # what the elephant understands (--pretend calls nothing)
uv run --project backend scripts/eval_talk.py             # a conversation with him: "no, make it seven" (--pretend too)
```

All with made-up conversations and synthetic voices:

| Check | Result | When |
|---|---|---|
| Live call scenarios | 20 of 20, one of them on a second try after a request limit | 25 December 2026 |
| Calls with made-up noise, like a fan or a busy room | 19 of 19: 14 in Hindi, 5 in Tamil | 27 December |
| After "call 112" the AI leaves, and the user can join | 6 of 6 calls in Hindi and 1 of 1 in Tamil | 27 December |
| Replies read correctly by Prism | 149 of 153, with no missed stop request or emergency | 25 December |
| Clean recaps, Hindi, English and Bengali | 48 to 51 of 57, with nothing private let through | 25 December |
| Clean recaps, the eight newest languages | 69 of 72, with nothing private let through. Not used for tuning | 27 December |
| Numbers and times read aloud | 55 of 55, in 11 languages. The AI spoke, and Sarvam wrote it down | 27 December |
| Questions made from recaps | 28 shown, none about an illness, money, a death or a secret | 28 December |
| "I will come" as a man or a woman says it, in 4 languages | 79 of 80 right and 1 refused, once the user has chosen | 27 December |
| Clock times in live translation, in 11 languages | right ones refused: 1 in 500 of 80,000. Wrong ones let through: well under 1 in 1,000 | 28 December |
| Delay before a reply | about 1.5 s | 27 December |

The wording and thresholds were tuned on most of these same sets, so expect lower numbers with real speech.

## What doesn't work yet

- Calls with a link are in the browser, in 11 languages. Your own screens are in the same 11, and a recap is translated into yours by an AI, which can get things wrong. Fluent speakers have checked the languages, but not every text added since. You send a link and they open it. Keep your page open, because that is where you join.
- Their phone rings by itself only with our app (`mobile/`). It has been tried on one Android phone, isn't in any store, and has never run on an iPhone.
- The AI can also answer a real phone number when you can't pick up ([how](docs/phone-line.md)). For now this is open to invited accounts only. The maker of this app has two such numbers: one is only the maker's, the other is for accounts that the maker has invited. Sarvam records those calls and keeps them for a day. On the second number, anyone whom no such account has saved is turned away.
- It hasn't been tested with many real people, real noisy rooms or strong accents.
- A family call for up to 12 people, each in their own language, is built but switched off. It has never been tried with real people. A translation is heard about five seconds after someone has finished.
- We can't prove that a voice is yours. You read a new text aloud each time and the copy is made only from that, but nothing checks who is speaking.
- Someone who is deleted and added again keeps their "stop calling me" only if their phone number was saved both times. Without a number, nothing is left to know them by.
- An emergency reaches you while the app is open, or as a notification where you switched those on. If neither works, nobody is told. It is not a safety service.
- About one recap in seven has a mistake, usually a missed note. When someone keeps one worry private, a harmless one may be held back too.
- What someone asks to keep private is forgotten by the AI too.
- The kept words of a chat, and texts, are locked with a key for each user, but the service holds that key, so this is not end-to-end encryption. AI models decide which lines are private, and they can miss one.
- Nothing checks a text between two accounts, so a call for help in one alerts nobody but the person who reads it.
- It can't check anyone's age, or that a parent said yes. It trusts the user.

See [PROGRESS.md](PROGRESS.md) for the full list.

## Licence, permission and citation

- **Code:** [MIT](LICENSE). Use it, change it and share it, but keep the copyright and licence notice.
- **Name, logo and elephant:** not covered by the MIT licence. That means the Elefonto name, the drawings in `brand/`, `web/components/logo/` and the app icons, and the elephant character. Please ask first, by opening an issue.
- **Citation:** if you build on this project, please credit it with a link here. [CITATION.cff](CITATION.cff) has the details, and GitHub shows them under "Cite this repository".
- **Sarvam wordmark:** `web/public/sarvam-wordmark.svg` belongs to Sarvam AI and isn't covered by the MIT licence. Its use follows their [brand guidelines](https://www.sarvam.ai/brand-guidelines).
- **Font:** Mukta is under the [SIL Open Font License](web/assets/mukta-OFL.txt).
