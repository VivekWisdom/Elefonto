# M38: an admin app (first part built)

Asked for on 27 December 2026. The first part was built on 28 December: "What is there" below. The rest is a plan.

**Do we need one? Yes, once people other than the owner use what costs money or records calls.** Today every feature is on or off for everyone, through a setting on the server and a new deploy. Nobody can switch one off for one account, see what an account costs, or answer "please delete my data" without the database.

## What is there

`/admin`, opened from Settings, only for an account with `is_owner` that is signed in with Google, or the owner's own space. Everyone else gets the API's answer for a route that doesn't exist, and the page shows the text of a page that doesn't exist. (Its HTTP status is still 200, and the tabs stand below it: a real 404 needs `web/proxy.ts`, which `test_assetlinks.py` rules out.) `/numbers` shows the same page with the counts open. It is in English in every language, and its texts are beside it (`web/app/(app)/admin/texts.ts`).

- **Phone numbers:** whose the owner's number is, a warning if that account is gone or a setting is missing, and "Link to another account": an email, then one question with the name. The link is kept in the database and wins over `LINE_USER_ID`. If the linked account is deleted, the number belongs to nobody until it is linked again. Linking moves no people and no saved numbers. The line can also go back to the owner's first space, which has no email. The page warns if the account has no browser with notifications and no phone with the app. Join works only for the account in `LINE_USER_ID`, because the phone it rings is set at Sarvam, and the card says so.
- **Features,** for everyone: phone alerts, Join, the shared number, ringing ordinary phones, messages in one's own voice, texts in the chat, the elephant's card, saving the words of chats, questions from recaps, the week plan's agent. A feature that the server's settings don't have can't be switched on here. "Only my people" has no switch: a user chose it to turn strangers away, and off would let them in.
- **Accounts:** name, email, since when, admin or not, and whether they may use the phone line, with its switch. Search by a part of the email. At most 50 are shown. If two accounts have one email, access can be taken from both and given to neither.
- **How it's going** and **What people wrote,** as they were on `/numbers`.
- **Changes:** who changed what and when, written down before the change. It holds only the numbers of accounts, so nothing about a deleted one stays, and the database refuses to change a line or to delete one of the last year. The daily clean-up drops older ones through `forget_old_changes()`. If a change fails after its line was written, a second line says so.

**A call that goes on while the number is linked** belongs to the account it was answered for. The time of the link decides. The new account gets nothing of a call that began before it: the message is lost and counted as a fault, so the owner is told, but a stop or an emergency in it counts for the earlier account. If Sarvam doesn’t say when a call began, it counts as five minutes long, the longest there is. A call that began after the link is for the new account. The one exception is a caller who heard the name of an account that had the number earlier, and not the new one’s: that message is lost and counted too. A neutral name, the same name in another script, no name or a changed one loses nothing. A call that seems to have begun before the link, or has no start, is still for the new account if the caller heard its name and no earlier account has the same. During the call nobody can tell when it began, so for ten minutes after a link a call for help alerts both. If the earlier account can’t be looked up in two tries, the one in `LINE_USER_ID` is alerted.

**By hand, on 28 December 2026:** the owner's account was made an admin (`is_owner`), and the first number was linked to it on the server. A link made on the page wins over that one.

**Off stops what is new.** What is there can still be read, answered, downloaded and deleted. A stop and a call for help always count. Someone who had chosen to save the words of chats reads in Settings that it is paused, and no message, invite, setup or guide says then that chats are written down. With the shared number off, the numbers saved for it can still be seen, changed and removed.

How the switches are read (`backend/src/elefonto/switches.py`): beside the user or beside the look-up of a phone call, never after it, and kept for 5 seconds. If they can't be read, the last known answer counts, and a server that has none goes by its settings. Two things need a sure answer. **Writing down the words of chats:** without one nothing is written down. **Whose a phone line is:** a server that can't read the link and never knew it answers 503, and nothing about the call goes to the account in `LINE_USER_ID`. It asks twice before that: within 4 seconds in all at the start of a call and for a call for help, because the agent waits 5, and with the ordinary time for each try once the call is over. The agent then only takes a message, or says 112 again, and a finished call is counted as a fault and saved nowhere until Sarvam sends it again. A server that found the table missing knows that nothing is linked, until it reads a real answer, and one failed read doesn't change that. A server that read the link before it was changed, and then can't read it in time, still answers for the old account, for up to a day. It can't know better, so the page says after linking that a new deployment makes all servers forget that account. Before the migration `20261228130000_admin.sql` everything is as the server's settings say, and the page changes nothing but who may use the phone line.

## The rule for everything here

**An admin runs the service and doesn't read anybody's life.** No screen, export or search shows a recap, a mood, a kept line, a letter, a message, a voice, a person's name on someone's list, or a phone number. An admin sees an account's name, email, dates, switches, counts and costs. The API can't return more, and a test holds that.

## Version 1, as planned

| Screen | What it shows | What it can do |
|---|---|---|
| **Accounts** | Name, email, signed in since, last used (a day, not a time), number of calls, cost this month | Search by email. Pause an account, end its sessions |
| **Features** | Each feature: off, named accounts, or everyone | Switch it, for all or for one account, without a deploy |
| **Limits** | Daily limits and how much is used | Change them, for all or for one account |
| **Costs** | Sarvam and LiveKit, by day and by feature | Set a daily amount at which paid features switch off by themselves |
| **Reports** | Copied voices that were reported, feedback, faults | Mark as done. Block an account from copying voices |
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

## To decide

- Whether helpers are needed at all in the first year.
- Whether people are told when an admin pauses their account. Recommended: yes, on the screen, with the contact address.
- What an account may cost before it needs a paid plan.
