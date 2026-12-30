# Set-time calls that bring you in (M42): design

30 December 2026, second version. **Approved by the owner on 30 December, and built with made-up services. No real call was made.** The first version left the five-minute limit, two older faults and the agent's mistakes for later. The owner asked for a design that covers them now.

> **Changed on 30 December, with the owner's yes.** Sarvam's console gives a tool neither the words of a call nor its length while it goes on. So the agent passes on only what they just said, with its own last sentence, and our server counts the answers and the time. What follows from that: an answer that Prism didn't read isn't read again with the next one. So the agent asks once more if it was the first (`again`), the word lists look at the others for a stop and an emergency, and who has the phone is remembered in the database. One version of the agent serves both ways. Where the text below says otherwise, [bring-in.md](../../../voice-agents/bring-in.md) is right.

## What it is for

At a time the user set, the AI rings Mammi and asks whether she is free to talk. If she is, the user's phone says so, and one press puts the two together. If the user doesn't come, the AI keeps her company as it does today.

**It has failed if** Mammi is told that the user is there when they aren't, if she waits in silence, or if the user isn't told while she is still on the line.

## The main idea: our server listens along and decides

Before each reply the agent calls one tool, `what_next`. Sarvam sends our server the words said so far, the length of the call and our ticket. Prism reads them, as on every call by link, and plain code answers with one word:

| Answer | The agent |
|---|---|
| `chat` | goes on chatting |
| `told` | says "I'll let Vivek know right away", once, and asks a short question |
| `connect` | says "I'll connect you now. If it doesn't work, Vivek will hear that you were free", and transfers |
| `goodbye` | says that Vivek will hear she was free, says goodbye and hangs up |

**Why this is the best way.** The first version trusted the agent to notice her yes, a stop and an emergency by itself, and nobody could have seen it miss one. Now:
- A missed yes is found at her next answer, because each request brings all the words again.
- "Nobody is connected after a stop or an emergency" holds in code. `connect` is given only once her last words were read. If Prism doesn't answer in time, it is `chat`, and the next answer is tried.
- The agent has one tool in place of three, and no decision of its own.
- The agent still says 112 and calls `alert_who_asked` by itself, as today. That is one more net, not the only one.

**What it changes:** today our server gets her words only after the call. Here it gets them during the call too. They are read by Prism, and never logged or saved at that moment. What a caller says can't give an order: the words only answer yes-or-no questions. CLAUDE.md, `join.md` and `/privacy` say this in the same commit.

## One call, step by step

1. **5:55 PM.** Our server checks what only the user can put right: their own number, their minutes, the switch. If something is missing, the notice says what, while there is time. Otherwise: "Elefonto AI rings Mammi soon and asks if she's free to talk with you. Keep your phone near."
2. **6:00 PM.** `ring_once` looks at every rule again and rings, once.
3. **First words, all fixed:** the two sentences of `timed_calls.OPENING`, then "Vivek would like to talk with you. Are you free now?"
4. **She says yes.** We note the moment and answer `told`. After the answer, "Mammi is free now" goes out.
5. **The user opens `/live#<id>` and presses Join.** The press counts for 90 seconds. Then the page asks again, so that nobody is connected to a phone that was put down.
6. **At her next answer** the agent hears `connect`, once. The AI is gone.
7. **Nobody comes:** after six of her answers, or five minutes, the agent hears `goodbye`. The recap says "She was free to talk", with a Call button.

## What can happen, and what we do

| What happens | What we do |
|---|---|
| She isn't free | An ordinary set-time call. No notice, only the recap |
| She says yes only later in the call | It counts from then on |
| Somebody else picks up | Prism is asked whether another person speaks. Then it isn't a yes. The agent asks for her once, else says goodbye |
| A child picks up | The agent says sorry and goodbye. Never a yes |
| She hangs up after her yes | The notice changes to "She was free. Call her" |
| Stop, before or after her yes | Never connected. Saved as a stop by the check after the call, as today |
| Emergency, also just as the user presses Join | 112 first. Never connected. The alert takes the place of "free now" |
| The user presses Join twice, or on two devices | One `connect` |
| The user presses Join too late | The page says that the call is over, without blame, and offers to call her |
| Pressed, but she goes on talking | The page says: "Your phone rings once she has finished speaking" |
| She falls silent | The agent's own nudge speaks after some seconds. After two without an answer it hangs up |
| The user's phone is off, busy or declines | She was told before the transfer what happens then. The page asks after 45 seconds whether it rang, and offers to call her |
| The notice can't be delivered | The agent never said that it arrived. The chat goes on, and Today shows that she is free while the call lasts |
| Prism or our server is down | `chat`. After two failures the agent ends kindly after six answers. Nobody is connected |
| Sarvam reports late, twice or never | Counted once. A long talk isn't taken for a call that nobody could check |
| Two set-time calls at the same moment | Each has its own ticket and page |
| Their number, their yes or the switch is gone by 6 PM | Nobody is rung. The user reads the usual sentence |

## The three questions of the brief

**1. Where the state is kept: new columns on `phone_rings`.** One row is one ring, so it can't be counted twice. A linked row in `together_calls` would also be counted by its limit of three a day, its pause and its switch, and two rows can disagree. Today's calls neither read nor write the new columns, so a missing migration harms nothing.

**2. The limit of five minutes: settled now, whichever way Sarvam behaves.** Its pages don't say whether **Max call length** still ends a call that was transferred. So the new version gets the most it allows, 60 minutes, and our server ends the AI's part with `goodbye` after five. If the limit still counts after the transfer, the two have about 55 minutes. If it doesn't, nothing cuts them off. `connect` is given up to the last moment before `goodbye`.

**3. The words from before the user joins: kept and read for the recap, as the owner wishes.** On the real Join calls Sarvam's transcript ended with the transfer. We don't rely on it: everything of theirs after the agent's last line is dropped, after a look for a stop and an emergency.

## What the user chooses

The form gets one choice: **The AI talks to them** (as today, and the default) or **Bring me in if they're free**. The second one:
- always has a notice before the call, 5 minutes unless changed.
- has no typed message for now, as the brief says.
- asks how the user comes in: **My phone rings** (built first) or **I talk on the page** (after it, in the same part).

"My phone rings" needs the user's own number, and it can't be the number that is being rung. Sarvam's page says to choose one type of destination for each agent, a phone number or an address, so each way has its own version of the agent.

## Older faults that this part fixes too

Each has its own commit and its own failing test, before the new kind is built.

1. **Minutes.** With `PHONE_MONEY=1`, a set-time call and a ring by a press use up none, though CLAUDE.md says that every way to a phone does. Both get `why_not`, `hold` and `settle`.
2. **Consent.** "Press Call, and the two talk" also puts people through on a yes that doesn't speak of it. The new sentence covers both, and both need it. So whoever agreed before has to be asked again for that call too. This is the one thing that changes with the new switch off.
3. **Costs on `/admin`.** After a talk on the page the AI's part is missing if Sarvam reports late.

## Her yes

One sentence is added to the message, in 11 languages: "If I'm free, the AI may put me through to you, and the recording may go on while we talk." Her yes to it is saved apart (`people.connect_told_at`), and counts only if it isn't older than `consent_at`. The sentence is shown only where one of the two kinds is switched on.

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

## Rules in code, each with a test

- The disclosure comes first. No model writes it, the question, or the answer of `what_next`.
- Right before the ring: consent, stop, 18 or over, hours, the day's limits, the switch. Before `connect`: stop, emergency, the switch, the press, and on the page that the user is in the room.
- One ring counts as one of the day's two.
- Only the owner of a call sees `/live#<id>` and can join.
- On the user's own phone the call ends as "not known", and Today asks once. On the page the room shows that the two talked.
- No log holds a number, a name, a word or a code.

## Where this differs from the brief

| The brief | Here | Why |
|---|---|---|
| The agent calls a tool once after her yes, and another before later replies | One tool before every reply, with the words said so far | A missed yes or stop is found, and code decides |
| The agent tells her that the user has been told | "I'll let Vivek know right away" | It is true also if the notice never arrives |
| The notice disappears when the call is over | It changes to how the call went | A browser must show something for every push, and a line on Android can only be replaced |
| The way the user comes in is known when it rings | The same, with a version of the agent for each | Sarvam allows one type of destination for each agent |
| With the switch off nothing changes | Except "Press Call", which needs the new yes | Otherwise people are put through who never agreed to it |

## What only a real call can show

The design holds either way, and nothing waits for these answers:
- in which form Sarvam sends the words during a call. If we can't read them, nobody is connected. A text chat shows this before any call.
- whether the limit survives a transfer (above).
- what she hears while the user's phone rings.

## Switch and order

`Feature.BRING_IN`, `BRING_ME_IN=1` (off by default), `BRING_ME_IN_AGENT_VERSION` for the user's phone and `BRING_ME_IN_PAGE_AGENT_VERSION` for the page. It also needs everything that set-time calls need.

1. The three older faults.
2. The migration file, the rules in `core/`, and `what_next`.
3. The user's own phone, from the timer to the question on Today, against a pretend agent that follows the written steps.
4. The page, through the bridge.
5. The form, the notices, `/live`, the recap and the message for her yes, in 11 languages.
6. `voice-agents/bring-in.md`, the evaluation script (written, not run), and the papers.

Every line of the table "What can happen" is a test, and so are the eleven conversations of the brief. Then I stop again. No migration is run, and nothing at Sarvam or LiveKit is touched.
