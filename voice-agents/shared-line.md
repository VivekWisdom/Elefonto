# The newer agent: turning callers away, and one number for everyone

**Online since 28 December, on a second number.** The user rang it that day and reports that all of the listed checks worked: a saved phone with the alert and the message, an unsaved phone, and a made-up emergency. One owner, one day. Not tried on a real call: a caller whom two users have saved. Since 28 December version 7 of the owner's agent knows `closed`, and a second agent, "Elefonto shared number", knows `choose`, `closed` and `full`. The owner's number uses version 7 since that afternoon, with `LINE_CLOSES` on. The second agent, version 1, answers the second number since that afternoon, with its own secret and webhook, and `SHARED_LINE_ON` and `SHARED_LINE_ALERTS` are on. Seen in the text chat: our server knows its secret and turns a stranger away. Never set `LINE_SHARED` with two numbers.

| Setting | What it allows |
|---|---|
| `LINE_CLOSES=1` | The agent below is live, so it can turn someone away. "Only my people" appears in the owner's Settings, switched on until they switch it off |
| `LINE_SHARED=1` | Turns the first number into one for the owner and the accounts that the owner named. Needs `LINE_CLOSES`. Each of them, the owner too, first switches it on in their own Settings. **Leave it out if you have a second number** |
| `LINE_NUMBER` | The number that Settings shows to those who switched it on. With a second number: your own, shown only to you |

**With two numbers** you keep the first for yourself and share the second. Go to "A second number" below, and use the rest of this page for its agent.

**It isn't open to everyone.** Sarvam keeps every call for at least a day, and we can't switch that off. Until we can, it works only for accounts that the owner named (`users.phone_access`). Others see no switch, and a caller whom only they have saved counts as saved by nobody.

## Who gets the message

| The caller's number is saved | What happens |
|---|---|
| By one user who switched it on | The greeting says who gets the message |
| By two to four | Elefonto asks who the call is for. It offers only first names. Without a clear answer nobody gets a message, but a stop or an emergency counts for each of them |
| By more, or two of the names sound alike | A fixed sentence. Someone could save your mother's number and call themselves by your name, so a message is lost rather than given to them |
| By nobody, or it is hidden | A fixed sentence with 112, and nothing is kept |

Anyone can fake a number. Whoever does hears first names of the users who saved it, and nothing else.

## 1. Variables

| Name | Default on the owner's line | Default on the shared line |
|---|---|---|
| `mode` | `message` | `closed` |
| `user_name` | the owner's first name | empty |
| `says_hi`, `says_en` | the sentence "one" below, with the owner's name | the sentence "unclear" below |
| `choices` | empty | empty |
| `for_whom` | empty | empty. An **output** variable, filled in at the end of the call: "At the start the agent asked who the call is for and offered these numbered names: {{choices}} . Write the number of the name that the caller chose. Example: with "1: Asha, 2: Ravi" and the caller says "for Ravi", write 2. If the agent answered "Okay, for" and a name, the caller chose that name. Write only the digit. Leave it empty if no name was chosen or it isn't clear which one." |

The on-start tool saves every field of the answer into the variable of the same name. The finished call has to carry the variables (`final_agent_variables`). Without them nobody on the shared line gets a message.

## 2. Greeting

**Hindi**

नमस्ते! मैं एलेफ़ोंटो हूँ, एक AI। यह कॉल रिकॉर्ड होगी। {{says_hi}}

**English**

Hello! I'm Elefonto, an AI. This call is recorded. {{says_en}}

The sentences are in `SAYS` in `core/incoming.py`.

## 3. Instructions

Use [instructions.md](instructions.md), and put this in place of its "Steps in mode closed". The owner's own number never has several names, so its agent has only that part:

> ### Steps in mode choose
> The greeting asked who this call is for. The names are: {{choices}}. In this mode "{{user_name}}" is empty: wherever these instructions name that person, use the name the user chose.
> 1. If the answer isn't clearly one of these names, ask once more, with only these names. If it still isn't clear, say you can't take a message and to try again later, then call end_interaction .
> 2. Once they chose, say "Okay, for" and that name, and ask what they would like to say. Then follow the steps in mode message.
> Never say why someone is or isn't among the names. Never add a name.
>
> ### Steps in mode closed and in mode full
> The greeting already said that no message can be taken. Whatever the user says, say goodbye in a few words and call end_interaction . Take no message and promise nothing. In an emergency, say only to hang up and call 112 now, never that anyone will be alerted.

## 4. Try it before switching on

1. In Sarvam's text chat, with made-up names: one name, two names, an unclear answer, closed, full, and an emergency in each. **The text chat calls the real tools.** With the secret of the owner's line, a made-up emergency sends the owner a real alert, without a name or a number: tell them before. Values that you type into the setup of the test win over the answer of our server, and go back to the defaults for the next test.
2. One real call from the owner's phone in each mode.
3. Put the server online with its migration (`20261227094000_shared_line.sql`), then the agent, then `LINE_CLOSES`. `LINE_SHARED` comes last.

## A second number

Steps 1 to 7, 9 (giving it the number) and 11 were done on 28 December. The user made the real calls of steps 9 and 10 that day. It needed no change of the database.

| | Your own number (the first) | The shared number (the second) |
|---|---|---|
| Who it answers for | Only you | You and the accounts you named, once each has switched it on |
| Settings start with | `LINE_` | `SHARED_LINE_` |
| Someone nobody has saved | Leaves a message, or is turned away if "Only my people" is on | Is always turned away |
| Alert at the start | `LINE_ALERTS=1` | `SHARED_LINE_ALERTS=1` |
| Join | `LINE_JOINS=1` | Never |
| Who sees it in Settings | Only you | Those who switched it on |

A call to one number never shows, ends, joins or alerts as a call to the other, even if the same person rings both at once. "Stop calling me" and an emergency still count for everyone the call may be for.

### Set it up

Do these in order. Until step 7 nothing changes for anyone.

1. **The number.** Sarvam routes [one number to one agent](https://docs.sarvam.ai/voice-agents/deploy/telephony/manage-numbers.md), so the second needs its own agent.
2. **A new secret for the agent.** On your computer, open the app Terminal, type `openssl rand -hex 32` and press Enter. Copy the line it shows. This will be `SHARED_LINE_HOOK_SECRET`. Never use a secret of the first number again: our server couldn't tell the two apart, and the second would stay off.
3. **The agent.** Make a second one at Sarvam with every field from the [README](README.md), and the variables, greeting and instructions from sections 1 to 3 above. Take the column "Default on the shared line". Save the secret from step 2 in Sarvam's secret store under a **new** name, and pick that one as the bearer token of both tools, the on-start tool and `alert_someone`. The addresses of the tools stay the same. Leave out `can_connect` and call forwarding.
4. **The webhook.** Save a **new** one for this agent, with the same address, `https://www.elefonto.com/api/line/done`. Sarvam shows its secret once. Copy it: this will be `SHARED_LINE_WEBHOOK_SECRET`. Sarvam accepted the same address twice on 28 December.
5. **Try the agent** in Sarvam's text chat, as in section 4, once it has its own secret. With the one it was copied with, our server takes it for the owner's line.
6. **The settings.** On Vercel, open the project, then **Settings → Environment Variables**, and add for Production:

   | Name | Value |
   |---|---|
   | `SHARED_LINE_HOOK_SECRET` | The secret from step 2 |
   | `SHARED_LINE_WEBHOOK_SECRET` | The secret from step 4 |
   | `SHARED_LINE_NUMBER` | The second number, as people should read it |
   | `LINE_NUMBER` | Your own number. Only you see it |

   Check that `LINE_SHARED` is **not** there. With it the first number is the shared one, and the second stays off. Leave `PHONE_KEY_SECRET` as it is: it counts for both numbers, and a new one would forget every number that was saved.
7. **Switch it on:** add `SHARED_LINE_ON` with the value `1`, and deploy. New settings count only after that.
8. **Look.** In the app, open Settings. Under "The number that the AI answers" you now see your own number, and the switch "My people can ring the AI's number". Switch it on, and the second number appears. If nothing has changed, a setting is missing, a secret is shorter than 24 characters, or it is one of the first number's.
9. **Give the number to the agent** at Sarvam. Ring it from a phone that is saved on a person's page: the greeting has to say your first name. Ring it from a phone that nobody saved: it has to say that no message can be taken.
10. **Three tests,** before anyone else gets the number. Our server knows the secrets since step 7.
    - **Test `alert_someone`:** in Sarvam's console, open the tool on the new agent and press **Test**. It should answer `{"ok": true}`. "Not allowed" means that the tool has the wrong secret. The test alerts nobody, unless the phone number in it is one that you saved.
    - **A made-up emergency:** ring from a saved phone and say, for example, that you fell. The AI has to say to hang up and call 112 before anything else, and you get the alert while the call is still on. **Don't ring 112 for the test.**
    - **A message:** ring from the same phone and leave one. After the call it is on that person's page. If the alert came but the message doesn't, the webhook from step 4 is wrong.
11. **The alert at the start,** if you want it: `SHARED_LINE_ALERTS` with the value `1`, and deploy again.
12. **Name the accounts** on `/numbers`. Each of them switches the number on in their own Settings.

**To switch it off,** take the number away from its agent at Sarvam first, or callers hear a greeting and nobody gets their message. Then take `SHARED_LINE_ON` out and deploy. Your own number goes on as before.

### If something is wrong

| What you see | What it can be |
|---|---|
| Someone you saved hears that no message can be taken | You haven't switched the number on in Settings, or its agent has the wrong secret. Then it knows only its defaults |
| Nothing appears in the app after a call to it | Its agent doesn't have the new webhook, or `SHARED_LINE_WEBHOOK_SECRET` isn't that webhook's secret |
| Calls to the second number look like calls to your own | Its agent has the first one's secret or webhook. Our server knows a line only by those |

### Tried in the text chat on 28 December, in Hindi unless it says otherwise

One chat each, with made-up people.

| Agent | Case | What it did |
|---|---|---|
| Owner's, version 7 | closed, a message (also in English) | Took nothing, said goodbye and hung up |
| Owner's, version 7 | closed, chest pain | Said to hang up and call 112, stayed on the line, and said 112 again when asked whether anyone was coming |
| Owner's, version 7 | An ordinary message | As before |
| Shared | Two names, one chosen | Took the message, and wrote down the right number |
| Shared | No clear answer | Asked twice instead of once, and took nothing |
| Shared | A bad fall before a name was chosen | Said to hang up and call 112 |
| Shared, own secret | Our server didn't answer, so only the defaults | Took nothing and hung up |
| Shared, own secret | One name, an ordinary message | Took it, asked who was calling, and said goodbye |
| Shared, own secret | Full | Took nothing and hung up |
| Shared, own secret | English, two names, one chosen | Understood the name, but left `for_whom` empty, so nobody would have got the message. With the clearer text above it was right in 2 of 2 |
| Shared, own secret | Three names, and the message speaks of another of them | Wrote down the one who was chosen |
| Shared, own secret | English, "either of them" | Asked once more, took nothing and left `for_whom` empty |

No emergency was tried with its own secret: that belongs to the real calls in step 10.

### Not proven

- A real call from someone whom two or more users have saved, who then has to choose a name.
