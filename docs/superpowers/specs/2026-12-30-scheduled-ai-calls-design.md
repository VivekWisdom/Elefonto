# Scheduled calls by the AI: design

30 December 2026. **Approved by the owner on the same day, with the four changes marked "changed" below. Built only on the local branch `scheduled-calls`, and switched off.**

## What it is for

The owner wants to set a day and a time, and then the AI rings someone, asks how they are or passes on something, takes a message, and sends a recap. Today each such call needs a press and the number typed again.

**It has failed if** someone is rung who didn't agree to it, if a call can't be stopped, or if it takes the place of the two talking. So the recap ends with a Call button, as now.

## Decided

- The call goes out by itself. No press at that moment.
- A notice comes 5 minutes before, and the user can change that.
- By default the AI asks how they are. The user can change what it says when they make the reminder.
- The user types a message, the AI writes it better, and the user approves it before the reminder is set.
- Every message is checked for safety.
- **Changed:** the agent for calls that go out, "Elefonto rings", does these too. No third one.
- **Changed:** all 11 languages.
- **Changed:** a mood is noted, as after a call by link.
- **Changed:** what was said is kept, and the AI reads it to tell the user what it noticed over several calls.
- The owner says that the legal question is settled. What settled it isn't noted here.

## What the user sees

In the form for a reminder:

    When it's time      ( ) Remind me   (•) Elefonto AI rings them
    Their number        +91 …                      kept locked, only for these calls
    What should it say? Ask if the parcel came.
                        [Write it better]
      Elefonto AI will say:
      "Rohan wants to know how you are, and whether the parcel came."
                        [Use this]  [Change it]  [Use my words]
    Tell me before      5 minutes  (none, 5, 15, 30, 60)

- With nothing typed, the AI asks only how they are.
- If the call is in another language, both texts are shown.
- The notice has two buttons: "Skip this time" and "I'll call myself". Without a press the call goes out.
- Afterwards: the recap, or "Nobody picked up" with a Call button.

## The call

1. A fixed opening that no model writes: it is an AI, it calls for the user, the call is recorded, and they can say that they don't want such calls. Only then the approved text, word for word.
2. It listens, takes a message, and ends. It gives no advice, and never claims to be the user.
3. The recap answers what was asked. Private things stay out. No mood, as on every phone call: the notes say what they said about how they are.

## Rules in code, each with a test

- **Their yes:** the message that asks for it now says that the AI may ring at set times. No earlier yes counts.
- **Before each ring** everything is checked again: consent, stop, 18 or over, the hours they chose, the switch on `/admin`, and that the account is still invited.
- **One try a day** for each person, never a second one. The limits stay at 2 calls a day for each account and 10 for all. Since later that day a third call on one day is refused when it is set, and the notice names the limit if a press used up the day.
- **A stop** ends the schedule and deletes the number. A call that nobody could check pauses it.
- **If the two talked that day,** the call is left out, as a reminder is today.
- **More than 10 minutes late,** it doesn't ring, and the user is told.
- **Someone's chosen hours** are never shown. If they are in the way, the user only reads that it didn't ring.
- **The approval** fits only the exact text and language. A changed text is checked and approved again.
- **Refused in a message:** requests for money, codes or passwords, threats, medical, legal or money advice, and speaking as if it were the user. If the check fails, nothing is set.
- **The number** is locked with the user's own key, as kept words are. It is never logged, and it is deleted when the schedule ends, after a stop, and with the person or the account.

## Approaches

| | For | Against |
|---|---|---|
| **A. The call goes out by itself (chosen)** | What the owner wants | The number has to be kept, and the rule "only with a press" changes |
| B. A notice, and one tap rings | Keeps that rule | No call if the notice is missed |
| C. A campaign at Sarvam | Its timer | Numbers and names would stay there, and our checks right before a ring wouldn't run |

**The timer:** Supabase's own (`pg_cron` with `pg_net`), every minute. It asks our server only when something is due. Vercel's free plan allows one every 15 minutes, too coarse for a notice 5 minutes before.

**The agent:** the same one, as a new version with its own setting (`TIMED_CALLS_AGENT_VERSION`). A call that a user presses for keeps version 1, so nothing in use changes.

## What changes in the project's rules

`CLAUDE.md` says that a reminder never calls anyone, that a ring needs a press for that one call, and that the number is typed each time and never stored. Those three get this one exception.

Two more rules change with the owner's decisions:

- **"Never a mood on the phone line."** It stays for calls to the number and for a ring by a press. Here a mood is noted, because the message that asks for their yes says so before. Words only, adults only, never after "don't tell how I am".
- **"No AI reads saved words."** It stays for the words of chats that a user keeps (`saved_words`). The words of these calls have a table of their own (`timed_words`), and the AI reads only that one. The message says both before their yes, and the call says that it writes. Lines that somebody asked to keep private never get there.

Sarvam gives us what was said only in English, translated. So that is what is checked, kept and read, in every language.

The rest: `/privacy`, `/open`, the guide and the message that asks for a yes change with it, in all 11 languages.

## Not in the first version

Setting such a call by talking to the elephant. A second try. Several people in one schedule.

## Order

1. Database, rules and timer, switched off. 2. Message: write better, check, approve. 3. The form, the notice and the recap. 4. The agent at Sarvam and its test replies (costs credits: ask first). 5. A real call to the owner's own phone (ask first). 6. Live, for the owner and invited accounts.
