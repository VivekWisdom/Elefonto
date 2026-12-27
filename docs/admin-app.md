# M38: an admin app (planned)

Asked for on 27 December 2026. Nothing here is built, except the small first step under "What is there".

**Do we need one? Yes, once people other than the owner use what costs money or records calls.** Today every feature is on or off for everyone, through a setting on the server and a new deploy. Nobody can switch one off for one account, see what an account costs, or answer "please delete my data" without the database.

## What is there

- `/numbers`: counts only, for the owner. Nothing about a person.
- "Who may use the phone line": the owner types the email of an account and gives or takes back access. This is the first switch for one account, and the pattern for the rest.
- What people wrote with "Tell us what you think".
- `faults` counts what broke, and `usage` counts what costs money.

## The rule for everything here

**An admin runs the service and doesn't read anybody's life.** No screen, export or search shows a recap, a mood, a kept line, a letter, a message, a voice, a person's name on someone's list, or a phone number. An admin sees an account's name, email, dates, switches, counts and costs. The API can't return more, and a test holds that.

## Version 1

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
