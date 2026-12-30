# Set-time calls that bring you in (M42): design

30 December 2026. **Waiting for the owner's yes. Nothing of it is built.**

## What it is for

At a time the user set, the AI rings Mammi and asks whether she is free to talk. If she is, the user's phone says so, and one press puts the two together. If the user doesn't come, the AI keeps her company as it does today.

**It has failed if** Mammi is told that the user is there when they aren't, if she waits in silence, or if the user isn't told while she is still on the line.

## One call, step by step

1. **5:55 PM.** The user's phone: "Elefonto AI rings Mammi soon and asks if she's free to talk with you. Keep your phone near." It can still be skipped.
2. **6:00 PM.** `ring_once` looks at every rule again and rings, once.
3. **First words, all fixed:** the two sentences of `timed_calls.OPENING`, then "Vivek would like to talk with you. Are you free now?"
4. **She says yes.** The agent calls our server (`free`). We note the moment, answer, and only then send "Mammi is free now". The agent says "I'll let Vivek know right away", and goes on chatting.
5. **The user opens `/live#<id>` and presses Join.** That only notes the press.
6. **Before its next reply** the agent asks our server (`connect`). It hears yes once, and transfers the call. The AI is gone.
7. **Nobody comes:** after about six of her answers the agent says that it will tell Vivek she was free, and says goodbye. The recap says "She was free to talk", with a Call button.

If she isn't free, it is an ordinary set-time call from step 4 on, without a notice.

## The three questions

### 1. Where the state is kept

| | For | Against |
|---|---|---|
| **A. New columns on `phone_rings` (suggested)** | One row is one ring, so it can't be counted twice. The ticket already names this row | The table gets about nine columns that most rows leave empty |
| B. A linked row in `together_calls` | The room and its webhook work as they are | Its limit of three a day counts it too, and so do its pause and its own switch. Each would need an exception, and two rows can disagree |

The columns: which way the user comes in, the code of the room, `free_at`, `join_pressed_at`, `told_agent_at`, `talked_at`, `ended_at`, `blocked_at` (a stop or an emergency), and the ID of the saved chat. All may be empty, and today's calls neither read nor write them, so a missing migration harms nothing that exists. The rules of `core/together.py`, also those of fault 1, take their times from here.

### 2. The limit of five minutes

Sarvam's pages say that **Max call length** ends the call and can be up to 60 minutes. They also say that the agent is off the call once it has forwarded it, and bills no agent minutes from then on. Whether the limit still ends the talk isn't written anywhere.

**Suggested: leave it at five, and let the first real call decide.** Join in the third minute and talk for six more.
- If the talk goes on, nothing changes.
- If it is cut off, the new version gets 60 minutes. Then our server ends the AI's part: it answers `connect` with `goodbye` once five minutes are over.

Until then our server says no in the last 20 seconds of the five minutes, so that nobody is put through into a call that is ending.

### 3. The words from before the user joins

**Suggested: yes, as you want it.** They are checked, kept and read for the recap as on any set-time call, and nothing after the transfer is.

On the real Join calls Sarvam's transcript ended with the transfer. We don't rely on that: on a call that was handed over, everything of theirs after the agent's last line is dropped. It is still looked at for a stop and an emergency, and then forgotten.

## What the user chooses

The form gets one choice: **The AI talks to them** (as today, and the default) or **Bring me in if they're free**. The second one:
- always has a notice before the call, 5 minutes unless changed. "Don't tell me" isn't offered.
- has no typed message for now.
- asks how the user comes in: **My phone rings** (built first) or **I talk on the page** (after it).

"My phone rings" needs the user's own number, saved in Settings, and it can't be the number that is being rung. If the number or the switch is gone when the time comes, nobody is rung, and the user is told.

**Two versions of the agent.** Sarvam's page says to choose one type of destination for each agent, a phone number or an address. So each way has its own version, and a way without one isn't offered.

## What our server answers

One new route, `POST /api/line/bring-in`, with the same secret and ticket as today. The agent sends only the ticket, a fixed word, and the length of the call, which Sarvam fills in. Never anything that was said.

| Word | When | Answer |
|---|---|---|
| `free` | Once, after her yes | Whether it was noted. If not, the agent doesn't say that it lets the user know |
| `connect` | Before each later reply | `yes` or `no`. In doubt `no`, within 1.5 seconds |
| `blocked` | After a stop | Noted. From then on `connect` is always `no` |

An emergency goes through `alert_who_asked`, as today. For these calls it also sets `blocked_at`, before the answer to the agent. Today the alert is saved only afterwards, which would leave a gap just as the user presses Join.

`connect` is `yes` only if all of this holds: she said yes, the user pressed Join for this very call, no `yes` was given before, no stop and no emergency, the switch is on, and on the page the user is in the room. The database gives it once, so two requests at the same moment can't both get it.

## Rules in code, each with a test

- The disclosure comes first, and no model writes it or the question.
- Right before the ring: consent, stop, 18 or over, hours, the day's limits, the switch.
- One ring counts as one of the day's two.
- The ticket says which call it is, and only its owner sees `/live#<id>`. So two calls can't be mixed up.
- News from Sarvam that comes twice, or a second press, changes nothing.
- On the user's own phone the call ends as "not known", and Today asks once. On the page the room shows that the two talked.
- No log holds a number, a name, a word or a code.
- A long talk isn't taken for a call that nobody could check. That pause begins after 10 minutes today, and Sarvam may report only once the two hang up.
- What the user's minutes cost counts here, as for every call that connects two people.

## Her yes

One sentence is added to the message, in 11 languages: "If I'm free, the AI may put me through to you, and the recording may go on while we talk." Her yes to it is saved apart (`people.bring_told_at`). It counts only if it isn't older than `consent_at`, so nobody who agreed earlier gets this kind of call. The sentence is shown only where this is switched on.

## The fixed question

No word shows whether the user is a man or a woman. Somebody who speaks each language should read it.

| | |
|---|---|
| English | {user} would like to talk with you. Are you free now? |
| Hindi | {user} को आपसे बात करनी है। क्या अभी बात हो सकती है? |
| Bengali | {user} আপনার সঙ্গে কথা বলতে চান। এখন কথা বলা যাবে? |
| Marathi | {user} यांना तुमच्याशी बोलायचं आहे. आत्ता वेळ आहे का? |
| Gujarati | {user} ને તમારી સાથે વાત કરવી છે. અત્યારે સમય છે? |
| Punjabi | {user} ਨੇ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨੀ ਹੈ। ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ? |
| Odia | {user} ଆପଣଙ୍କ ସହ କଥା ହେବାକୁ ଚାହାନ୍ତି। ଏବେ ସମୟ ଅଛି କି? |
| Tamil | {user} உங்ககிட்ட பேசணும்னு சொன்னாங்க. இப்போ பேசலாமா? |
| Telugu | {user} మీతో మాట్లాడాలనుకుంటున్నారు. ఇప్పుడు వీలవుతుందా? |
| Kannada | {user} ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡಬೇಕು ಅಂತಿದ್ದಾರೆ. ಈಗ ಆಗುತ್ತಾ? |
| Malayalam | {user}-ന് നിങ്ങളോട് സംസാരിക്കണമെന്നുണ്ട്. ഇപ്പോൾ സമയമുണ്ടോ? |

## Where this differs from the brief

- **The notice can't simply disappear.** A browser has to show something for every push, and a plain line on Android can only be replaced. So once the call is over, the same line changes to how it went.
- **"I'll let Vivek know right away"** in place of "Vivek has been told". The notice goes out after our answer, and nobody knows then whether it arrives.
- **Joining isn't instant.** The agent asks only once she has said something. The page says: "Your phone rings in a moment, once she has finished speaking."

## What rests on the agent

Our server decides who is connected. But only the agent hears her during the call, so these depend on its instructions, and have to be tried in text chats first:
- It notices her yes. If it misses it, there is no notice, only the recap.
- It asks before each reply. If it doesn't, Join does nothing, and the page says so after a while and offers to call her.
- It reports a stop at once. Prism finds a stop only after the call, as today.

What she hears if the user's phone is off or declines isn't known.

## Two things found while reading the code

1. **A set-time call and a ring by a press use up no minutes** when `PHONE_MONEY=1`, though CLAUDE.md says that every way to a phone does. It is off, so nobody is affected. Suggested: this new kind counts from the start, and the two older ones get a fix of their own.
2. **"Press Call, and the two talk" also puts people through** on a yes that doesn't speak of it. Suggested: once this is built, it asks for the new sentence too. That is a separate change, because with the new switch off nothing may change.

## Switch and order

`Feature.BRING_IN`, `BRING_ME_IN=1` (off by default), `BRING_ME_IN_AGENT_VERSION` for the user's phone and `BRING_ME_IN_PAGE_AGENT_VERSION` for the page. It also needs everything that set-time calls need.

1. The migration file, the rules in `core/`, and the route for the agent.
2. The user's own phone, from the timer to the question on Today, against a pretend agent that follows the written steps.
3. The page, through the bridge.
4. The form, the notices, `/live`, the recap, the message for her yes, in 11 languages.
5. `voice-agents/bring-in.md`, the evaluation script (written, not run), and the papers.

All eleven conversations of the brief are tests with that pretend agent. Then I stop again. No migration is run, and nothing at Sarvam or LiveKit is touched.
