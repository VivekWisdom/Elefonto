# M38: an admin app (two parts online)

Asked for on 27 December 2026. Both parts were built and went online on 28 December: "What is there" below. The daily limit followed later that day. The rest is a plan.

**Do we need one? Yes, once people other than the owner use what costs money or records calls.** Today every feature is on or off for everyone, through a setting on the server and a new deploy. Nobody can switch one off for one account, see what an account costs, or answer "please delete my data" without the database.

## What is there

`/admin`, opened from Settings, only for an account with `is_owner` that is signed in with Google, or the owner's own space. Everyone else gets the API's answer for a route that doesn't exist, and the page shows the text of a page that doesn't exist. (Its HTTP status is still 200, and the tabs stand below it: a real 404 needs `web/proxy.ts`, which `test_assetlinks.py` rules out.) `/numbers` shows the same page with the counts open. It is in English in every language, and its texts are beside it (`web/app/(app)/admin/texts.ts`).

- **Ten numbers** at the top: accounts, new this week, active today, in 7 and in 28 days, calls today, cost today and this month, open feedback, faults today. "Active today" and not "in the last 24 hours", because only the last day of an account is kept, never a time.
- **Costs:** today, this month and each of the last 28 days, by service and by feature, then the accounts that cost most. See "How costs are measured".
- **Daily limit:** the most that the app may cost in a day, for everyone together and for each account. See "The daily limit".
- **Phone numbers:** whose the owner's number is, a warning if that account is gone or a setting is missing, and "Link to another account": an email, then one question with the name. The link is kept in the database and wins over `LINE_USER_ID`. If the linked account is deleted, the number belongs to nobody until it is linked again. Linking moves no people and no saved numbers. The line can also go back to the owner's first space, which has no email. The page warns if the account has no browser with notifications and no phone with the app. Join works only for the account in `LINE_USER_ID`, because the phone it rings is set at Sarvam, and the card says so.
- **Features,** for everyone: phone alerts, Join, the shared number, ringing ordinary phones, messages in one's own voice, texts in the chat, the elephant's card, saving the words of chats, questions from recaps, the week plan's agent. A feature that the server's settings don't have can't be switched on here. "Only my people" has no switch: a user chose it to turn strangers away, and off would let them in.
- **Accounts:** in pages of 50, sorted by newest, last active or cost, with a search by a part of the email. Name, email, since when, admin or not. One that is opened shows its last active day, how many calls it started this month, the daily limits it reached, its cost by service and feature, and whether it may use the phone line, with its switch. If two accounts have one email, access can be taken from both and given to neither.
- **How it's going,** as it was on `/numbers`.
- **The elephant** (M39): how often he understood at once, asked, couldn't, or heard nothing in the last four weeks, and whether his card was pressed, closed or called wrong, by day, by language and by task. A language or a task with fewer than five sentences is only in "Others": five sentences, which can all be one person's. Below that the sentences that somebody chose to send after "That's wrong", which can be deleted, and a bench: one sentence of the owner's, said or typed, with every step he took. The bench has the owner's own people, so its routes are at `/api/elephant` and not under `/api/admin`. 
- **Health:** how fast the database answers, the faults of the last 7 days by kind, when the daily clean-up last ran (with a warning after 26 hours), and which settings this server has, as yes or no and never a value. The worker's settings aren't seen from here. Opening it calls neither Sarvam nor LiveKit.
- **What people wrote:** open ones first. Mark as done, or answer. Whoever wrote it reads the answer in Settings, under "Tell us what you think", with a mark until they open it. No email and no notification is sent. Name and email stand beside it only if the page said so before it was sent, so older ones have neither.
- **Changes:** who changed what and when, written down before the change. It holds only the numbers of accounts, so nothing about a deleted one stays, and the database refuses to change a line or to delete one of the last year. The daily clean-up drops older ones through `forget_old_changes()`. If a change fails after its line was written, a second line says so.

**A call that goes on while the number is linked** belongs to the account it was answered for. The time of the link decides. The new account gets nothing of a call that began before it: the message is lost and counted as a fault, so the owner is told, but a stop or an emergency in it counts for the earlier account. If Sarvam doesn’t say when a call began, it counts as five minutes long, the longest there is. A call that began after the link is for the new account. The one exception is a caller who heard the name of an account that had the number earlier, and not the new one’s: that message is lost and counted too. A neutral name, the same name in another script, no name or a changed one loses nothing. A call that seems to have begun before the link, or has no start, is still for the new account if the caller heard its name and no earlier account has the same. During the call nobody can tell when it began, so for ten minutes after a link a call for help alerts both. If the earlier account can’t be looked up in two tries, the one in `LINE_USER_ID` is alerted.

**How costs are measured.** `usage.py` notes what each request to Sarvam was billed for, and `core/prices.py` has the prices, in rupees before GST, with the day they were read. Only amounts are kept, by day in India, account, service and feature, for 13 months, so a corrected price corrects the past. A phone call that Sarvam delivers twice counts once: a fingerprint of its ID is kept for a week to see that. It is our own estimate, and Sarvam's bill is what counts.

- **From Sarvam's own answers:** tokens in, cached and out (105B, Prism, the open model), pages of letters, seconds of Dictate, the length of calls on the phone line and of calls that the AI places.
- **Worked out by us:** characters spoken or translated, seconds of live listening (LiveKit's metrics) and of the recording for a voice.
- **Too low:** a reply that was broken off before its usage came, a request we gave up waiting for, a call whose worker went down.
- **Without a price:** copying a voice, the week plan's agent, LiveKit (only the minutes in which the AI was in the call), and Sarvam's latest TTS model until `LATEST_TTS_PRICE` is set on the server.
- **Not measured:** the forwarding of a call with Join, the rent of the phone number, and our own scripts.
- **Nobody's:** visitors, deleted accounts, and calls to the shared number that were for nobody on a list. What the called person uses counts for the account that made the call.
- The prices of the chat models are introductory until the end of 2026. Read them again in January 2027.

**The daily limit** (built on 28 December, tested only with made-up people). Two amounts in whole rupees for a day in India: for everyone together, and for each account. Nothing set means no limit, and that is how it starts. `backend/src/elefonto/budget.py` is the one place that decides.

- **What stops** once an amount is reached, until midnight in India: starting an AI call or answering its link, copying a voice, hearing an opening, dictation, the elephant, letters, translations, questions from recaps, "This month", changes to a week plan, new messages in one's own voice, the AI ringing ordinary phones, and calls to the shared number. The amount for everyone stops it for everyone, the other only for that account. A new kind of use stops too, unless somebody puts it into `GOES_ON` in `core/limits.py`.
- **What goes on:** a call or chat that has begun, and its recap, a link that was answered before (three times in all: somebody whose line dropped has to get back in, and the database saves that the same way as a chat that was over), the check for a stop or an emergency, 112, alerts and rings for help, direct calls, texts, hearing and answering a message that was sent, what is said after the elephant's question, and reading, answering and deleting what is there.
- **The owner** counts towards the amount for everyone and is never stopped, as with every other daily limit. Somebody has to be able to look into it.
- **The phone lines:** the owner's own line goes on, whoever it is linked to. The shared number says that it can't take more messages today, and to call 112 in danger (the mode `full`). If the caller is on several lists, one that has reached its amount is enough for that, because nobody knows yet whom the call is for.
- **Who reads what:** a user reads that the AI has reached its limit for today and that people they are connected with can still be rung. Whoever opens a link reads the sentence that was there already: no more calls from this link today, please tell the person who sent it. Neither speaks of money.
- **It is always passed by a little.** Costs are saved after use, a call only at its end, and the answer is kept for 10 seconds. It is our own estimate, without what has no price, and the page says both.
- **No request waits longer.** The sum is read beside something that is written or read anyway, and given up after 2 seconds, or half a second while a call to the shared number waits. If it can't be read, the last known answer counts until midnight. A server that never had one stops nothing, because a limit for money must never stop calls by accident.
- **Notifications:** the owner gets one at 80% and one at 100% of the amount for everyone, once a day each. The database marks them in the step that finds them, so two calls that end at once tell once. If it reached nobody, it is tried again when costs are next saved, a minute later at the earliest. A changed amount is news again. The process that saves the costs adds them up with its own prices, so the worker needs `LATEST_TTS_PRICE` too.
- **What it can't stop:** somebody who deletes their account and signs up again begins at nothing for their own amount. The one for everyone still holds.

**By hand, on 28 December 2026:** the owner's account was made an admin (`is_owner`), and the first number was linked to it on the server. A link made on the page wins over that one.

**Off stops what is new.** What is there can still be read, answered, downloaded and deleted. A stop and a call for help always count. Someone who had chosen to save the words of chats reads in Settings that it is paused, and no message, invite, setup or guide says then that chats are written down. With the shared number off, the numbers saved for it can still be seen, changed and removed.

How the switches are read (`backend/src/elefonto/switches.py`): beside the user or beside the look-up of a phone call, never after it, and kept for 5 seconds. If they can't be read, the last known answer counts, and a server that has none goes by its settings. Two things need a sure answer. **Writing down the words of chats:** without one nothing is written down. **Whose a phone line is:** a server that can't read the link and never knew it answers 503, and nothing about the call goes to the account in `LINE_USER_ID`. It asks twice before that: within 4 seconds in all at the start of a call and for a call for help, because the agent waits 5, and with the ordinary time for each try once the call is over. The agent then only takes a message, or says 112 again, and a finished call is counted as a fault and saved nowhere until Sarvam sends it again. A server that found the table missing knows that nothing is linked, until it reads a real answer, and one failed read doesn't change that. A server that read the link before it was changed, and then can't read it in time, still answers for the old account, for up to a day. It can't know better, so the page says after linking that a new deployment makes all servers forget that account. Before the migration `20261228130000_admin.sql` everything is as the server's settings say, and the page changes nothing but who may use the phone line.

## The rule for everything here

**An admin runs the service and doesn't read anybody's life.** No screen, export or search shows a recap, a mood, a kept line, a letter, a message, a voice, a person's name on someone's list, or a phone number. An admin sees an account's name, email, dates, switches, counts and costs. The API can't return more, and a test holds that. The one exception is a sentence that a user chose to send after "That's wrong": the names we know are taken out, one we don't know can stay in, and it isn't saved who sent it. With few users the owner may still be able to guess, from the words, the language and the day.

## Version 1, as planned

| Screen | What it shows | What it can do |
|---|---|---|
| **Accounts** | Name, email, signed in since, last used (a day, not a time), number of calls, cost this month | Search by email. **Deactivate an account, and activate it again** (built on 31 December: `users.deactivated_at`, `core/deactivated.py`). Not built: end its sessions |
| **Features** | Each feature: off, named accounts, or everyone | Switch it, for all or for one account, without a deploy |
| **Limits** | Daily limits and how much is used | Change them, for all or for one account |
| **Costs** | Sarvam and LiveKit, by day and by feature | Set a daily amount at which paid features switch off by themselves |
| **Reports** | Texts between two accounts that one of them reported: both accounts, the reason and the day, and the text only if it was sent along (built on 31 December: `text_reports`, `api/reports.py`). Feedback and faults stand apart. Not built: copied voices that were reported | Close one, which deletes its text. Deactivate the account right there |
| **Requests** | "Delete my data" and "What do you have about me" | Delete an account, with its voices at Sarvam, after typing its email |
| **Log** | Who changed what, and when | Nothing: it can't be edited |

### Features with a switch

Phone line (shared number), only my people, the AI ringing ordinary phones, joining a phone call, messages in one's own voice, questions from recaps, live translation, the week plan's agent, copying a voice, calls to people without an account.

Three places decide, and the strictest wins:

1. The setting on the server, such as `LINE_JOINS`. Without it the feature doesn't exist, whatever the admin app says.
2. The switch for everyone: off, named accounts, or everyone.
3. The switch for one account.

**Never a switch:** the spoken AI disclosure, consent, "stop calling me", calling hours, 112, the rules for people under 18, and what is private. These are in code, and an admin can't change them.

## How it is built

- **The same app, not a second one:** `/admin` in the website, with its own routes in `api/admin.py`. A separate app would need its own sign-in, deploy and copy of the rules.
- **Who gets in:** `is_admin` on the account, signed in with Google, and a second step (a passkey). Set in the database by hand the first time, never through the app. Everyone else gets the same answer as for a page that doesn't exist.
- **Two roles:** the owner can do everything. A helper sees reports and accounts and can pause, but can't delete, change a limit or name another admin.
- **Every change is written down** before it happens: who, what, which account, old and new value. Kept for a year.
- **Tables:** `features` (key, state), `account_features` (user, key, on), `admin_log`, and `users.is_admin`, `users.paused_at`, `users.last_used_on`.
- **Speed:** the switches are read with the user, in the same request, so no call waits for a second look. If they can't be read, a feature that costs money or records counts as off.

## Rules, each with a test

- Nobody but an admin learns that `/admin` exists.
- The answers hold only the fields listed above. A test compares them with a fixed list, so a new column never shows up by itself.
- Pausing an account ends its links and rings at once. It never deletes anything.
- Deleting needs the email typed again. It deletes the voices at Sarvam first, as today.
- Switching a feature off takes effect on the next request, and never in the middle of an emergency.
- An email is never logged, never sent to a model and never put in a web address.

## In this order, each useful alone

1. **Features for one account and for everyone,** in place of `phone_access`. This is what opening the phone line to everyone who signs in needs.
2. **Accounts, pausing and the log.**
3. **Costs, with the daily amount that switches paid features off.** Before anything is opened to everyone.
4. **Reports and requests.**
5. **Helpers and the second step.** Until then only the owner gets in.

## Before the phone line opens to everyone who signs in

- [ ] Sarvam can switch recording off, or the caller's side of it is settled with a lawyer. Today every call is kept for at least a day.
- [ ] Sarvam has said whether the number must be declared for calls that the AI makes.
- [ ] Steps 1 and 3 above work.
- [ ] `/privacy`, `/terms` and the README say it.

## Later

- **Plans and payments:** what an account may use before it pays, and a way to pay.
- **Helpers with roles,** who see and do less than the owner.
- **Pausing an account,** which ends its links and rings and deletes nothing.
- **Messages to everyone,** such as about a planned break.

## To decide

- Whether helpers are needed at all in the first year.
- ~~Whether people are told when an admin deactivates their account.~~ Decided on 31 December: yes, with the way to write to us. Since 1 January 2027 that is the only page they see.
- What an account may cost before it needs a paid plan.
