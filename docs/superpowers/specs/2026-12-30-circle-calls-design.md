# A family call from a circle: design

30 December 2026. **Waits for the owner's approval. Nothing is built.**

## What it is for

A circle is the people you want to keep in touch with. Today it plans who calls whom. A call for all of them together is started somewhere else, under People, and knows nothing of the circle. Now it starts from the circle, and a circle never holds more people than fit into a call.

**It has failed if** somebody is thrown out of a circle that exists, if anybody is rung without a press, or if the AI hears somebody who didn't agree.

## How it works

1. A circle's page has a button, **Family call**. It makes a new link, good for 24 hours, and offers the message to send, as today.
2. The user sends it, to their group for example. Nobody is rung. Everyone who opens it says their name, their language, that they are 18 or over, and that an AI may hear and translate them.
3. While the call is open, the circle's page says **"Your call is open"**, who is in it, and has the buttons to go in, to send the link again and to end it. This is so on every device where the user is signed in.
4. When it ends, the link is dead. The next call gets a new one.

## At most 12 people in a circle

You and up to 11 others, for a family, for friends and for a club. Twelve is what one call holds.

| Today | Then |
|---|---|
| Friends and clubs: 8 at most | 11 |
| A family with a list: no real limit | 11 |
| A family without a list: everyone you have | Stays, if that is 11 or fewer |
| A circle that is larger already | Nobody is removed, and its week plans go on. To save changes, or to start a call from it, the user first picks 11 |

People under 18, or who said stop, can't be ticked, as today.

## What stays as it is

- The link still opens the call for anyone who has it, also someone who isn't in the circle. The app can't check who opens it, because they need no account. The user can take someone out, and then the link changes.
- The app keeps nothing of who was there or what was said. The row of a call only gets the number of its circle, and goes with the call.
- "Family call" under People stays, for a call without a circle.
- The switch "Family call" on `/admin` hides all of this.

## Approaches

| | What it means | |
|---|---|---|
| One link for each circle, always the same | Easy to find again in a chat. But whoever ever had it can come in later, also after they left the circle | Not taken |
| **A new link for each call** | One more message to send. An old link opens nothing | **Chosen by the owner** |

For "your call is open" on every device, the server gives the host's key to the signed-in owner of the call and to nobody else, as it does for calls by link (`api/by_link.py`). The key never stands in an address.

## What has to be built

- A migration: `family_calls.circle_id`, emptied when the circle is deleted. One open call for each circle: a second press opens the one that is there.
- The limit in `core/week.py` and `api/circles.py`, for new and changed circles only.
- The button and the open call on the circle's page, and the texts in 11 languages, written by hand.
- The guide, `/admin/features`, `/privacy`, `docs/plan.md` and `CLAUDE.md`.
- Tests: another account gets a 404 for the call and its key, a circle of 12 others is refused, a larger one from before keeps its people and its plan, a deleted circle ends no call, and two presses make one call.

## Left to the builder

Where the button stands, and the wording.
