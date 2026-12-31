# Missed-call line, reports, and deactivating an account

Approved by the owner on 31 December 2026 ("call pausing deactivate, and go do the all three").
Order: A, C, B. Test site only.

## A. A line about a missed call

**Why:** whoever was rung learned of it only on Today.

- Two accounts: a call that nobody answered puts "You missed their call." on the user's Android phones
  and in their browsers, where it takes the place of the ringing one. A press opens the person's page.
- It goes out when the caller gives up, or when anyone asks how the call stands after it stopped
  ringing (the caller's page and the called phone both ask while it rings). Ending the call is claimed
  in the database, so it goes out once. If both sides are gone before that, only Today has it.
- None after a decline, none for a silent call (outside their hours), and the caller learns nothing.
- A relative's paired Android phone, for a call by link: the page says that it stopped ringing or was
  left (`POST /api/calls/{id}/rang-out`). Once for a call (`app_devices.missed_for`). Never after a stop, an answer, or outside
  the hours. Installed apps don't tell us of a decline there, so the line comes then too.
- Switch `missed_line` on `/admin`.

Ways looked at: a new app that writes it itself (needs an install, and knows nothing when it is
closed); a timer in the database (every minute, for something that is over after 30 seconds); the
server at the moment the call ends. The last one was chosen.

## C. Deactivating an account

**Why:** the owner needs a way to stop somebody who harasses others, without deleting anything.

- `users.deactivated_at`. Set on `/admin`, on the account's page, asked once more, written to
  `admin_log` first. "Activate again" undoes it. Never for an admin.
- Refused by default: every request that changes something, unless it is on a short list
  (`core/deactivated.py`): deleting, declining, ending, a stop, a no, a call for help, language and
  hours, signing out, feedback, a report. Reading goes on. `allow()` refuses too, so nothing that
  costs money runs.
- Their open links, invites and family calls are over. Their set-time calls don't go out. A call that
  rings somebody can't be answered any more. A talk that goes on isn't cut.
- The phone line still answers people who ring a deactivated account: a stop and a call for help come in
  there. Leaving a message for somebody harasses nobody.
- Others who ring them get "silent", as outside somebody's hours, so nobody learns of it.
- Every page with tabs says that the account is deactivated, what still works, and how to write to us.
- A deleted account can sign up anew. Its connections are gone with it, so it reaches nobody without a
  new yes.

Ways looked at: a check in each route (one forgotten route is a hole); signing them out (then they
can't delete their things); one gate that refuses by default. The last one was chosen.

## B. Reporting a text

**Why:** two accounts write to each other and nobody reads it, so there has to be a way to ask for help.

- "Report" under a text that came from another account. Reason: harassment, fraud, threat, something
  else. "Send this text along" is off at first. One more tick ends the connection, off as well.
- The admin sees both accounts, the reason, the day, and the text only if it was sent along. Never
  another text. The page says all of this before it is sent.
- The other one is never told. 112 stands on the form.
- `text_reports`: one for each text and reporter; a second one takes the place of the first. The text
  goes when the admin closes the report, the row 90 days later, or with either account.
- `/admin` lists them, the open ones first, with the way to the account. Closing is written to the log.
- Switch `reports` on `/admin`. Goes on when the day's money is used up, and for a deactivated account.

Who reads it: the admin always with the text (easier to judge, but opens a private chat nobody agreed
to show); never with it (then a threat can't be judged); the reporter decides. The last one was chosen.
