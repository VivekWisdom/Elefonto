# One missed call, and you are told

Built on 30 December 2026, switched off. No real call was made. Facts about Vobiz come from search extracts of its own pages, read that day: the pages themselves weren't opened. What nobody has confirmed is marked **Not confirmed**.

## How it works

1. Your mother rings a number, as she would for any missed call. Nobody picks up, so it costs her nothing.
2. You get a notification, "Mammi: A missed call from their number." It opens her page, where you can call her.
3. Today shows it for two days, until you press it away or the two of you have talked.

**What she hears:** probably a busy tone after a second, not ringing. Our answer has to come before anyone picks up, so the call may end before it rings. Tell her once: "Ring it. When it is busy, I know." **Not confirmed**, and phone companies differ.

## What happens on our side

- Vobiz asks `POST /api/line/missed/<secret>` what to do with each call. We always answer `<Response><Hangup reason="busy"/></Response>`: also with a wrong secret, a hidden number, a database that is down, or with all of this switched off. The answer never waits for the database.
- Only then we look who it was. The number becomes a scrambled form at once and is never saved or logged. We look for it on the lists of the owner and of accounts that the owner named.
- **On two lists:** both are told. Neither learns of the other.
- **On no list:** nothing is saved, not even that someone rang. For up to a minute the scrambled number is in the memory of that server, so that a flood can be stopped.
- **A number can be faked.** So the caller hears nothing about anyone, nothing rings back by itself, and the text speaks of their number, not of them.
- **Outside your own hours** there is no notification. Today shows it.
- **They ring again and again:** one notification in ten minutes for each person. The time on Today moves on. If you press it away and they ring again, you are told again.
- **They asked us not to call them:** you still see that they rang. The stop stays as it is.
- Nothing of it reaches a model.

**A flood:** the same number is looked up once in ten seconds, and one server looks up at most 60 calls a minute. There is one row for each person on a list, so the table can't fill. During a flood of more than that, a real missed call can be lost.

## Its own number

Rent one only for this. The number that Sarvam's agent answers doesn't work for it:
- The agent picks up. Then the call costs her, and costs us.
- A call is either answered or refused, and Sarvam decides that for its number. It never asks us before it picks up.
- People should know which number does what: one listens, the other only tells you.

## What you do at Vobiz

1. Open an account and pass the identity check (KYC). Its pages say that trial numbers can't take incoming calls.
2. Rent one ordinary Indian number for incoming calls.
3. Make a secret on your computer: `openssl rand -hex 24`. It needs at least 24 characters, and only letters and digits.
4. Run the migration `20261230110000_missed_calls.sql`.
5. On the server set `MISSED_CALLS=1`, `MISSED_NUMBER` (as people should dial it, such as +91…) and `MISSED_SECRET`, and deploy. The settings of the phone line have to be there too, because the key for numbers is one of them.
6. At Vobiz go to **Voice → Applications** and make an application. **Answer URL:** `https://<our site>/api/line/missed/<secret>`. **Method: POST.** Leave the hangup URL and the fallback URL empty.
7. In that application choose **Attach Number** and pick the new number.

**Keep the method on POST.** With GET the caller's number would stand in the address and so in logs. We refuse such a call as well, but don't read who it was, so nobody is told.

**The secret is in the address.** Our code never logs it, but the hosting service shows the addresses of requests in its own log to whoever may open the project. If it gets out, someone could make up missed calls, but learn nothing. Then make a new one, and change it on the server and at Vobiz.

## Try it first

1. **Without a phone call.** Put a made-up number, such as +91 55500 12345, on someone on your list. Then:
   ```
   curl -d "From=915550012345" https://<our site>/api/line/missed/<secret>
   ```
   The answer is the line with `Hangup`, and a notification comes. With another number: the same answer, and nothing comes.
2. **With your own phone.** Save your own number for someone on your list, ring the new number, and listen: what do you hear, and how fast? Look at Vobiz under **Voice → Logs → Calls**: it should say refused and unanswered, and cost nothing. Look at your phone's bill or balance too.
3. **From another phone company,** and once from a landline, before you give the number to anyone.
4. **If no notification comes,** look into our log. "A missed call from nobody we could know" means that Vobiz sends the number in another way than we read it: change `phone_in` in `core/missed.py`, the only place that depends on Vobiz.

## What it costs

| | |
|---|---|
| For the caller | Nothing, as for every call that nobody picks up. **Not confirmed** for a call that is refused as busy |
| Each missed call, for us | Nothing: Vobiz says that a call refused like this isn't answered or billed. **Not confirmed** on a bill |
| The number | About ₹500 a month. Vobiz's own pages differ, and none we found has a full price list for India. Ask before you rent |
| Sarvam | Nothing. No AI is in it |

## What Vobiz's pages say, and what isn't confirmed

- `<Hangup>` as the first thing in the answer refuses the call before it is answered. `reason` can be `busy` or `rejected`.
- The question comes as a form with `CallUUID`, `From`, `To`, `Direction` and `CallStatus`. We read only `From`, from a form or from JSON.
- We should answer within one or two seconds. The first call after a quiet time may take longer, because our API has to wake up first. **Not confirmed:** how long Vobiz waits, whether it asks again, and what the caller hears then.
- **Not confirmed:** how `From` is written for a call in India. We read it with `+91`, `91`, `0` or none of them. A number of another country has to come with its country.
- **Not confirmed:** whether the caller's number always arrives, for every phone company and from a landline.
- **Not used:** Vobiz can sign its requests (`X-Vobiz-Signature-V3`). The signature covers only the address and a random number, not who rang, and checking it needs the key of the whole Vobiz account on our server. The secret in the address does the same with less to lose.

**Law:** nothing here rings anyone, so the rules for calls by machine ("Law first" in [phone-line.md](phone-line.md)) shouldn't be about it. That is our reading, not legal advice.

## Sources

[Hangup](https://docs.vobiz.ai/xml/hangup) · [What the request holds](https://www.vobiz.ai/docs/xml/request) · [Attaching a number](https://www.vobiz.ai/docs/applications/attach-number) · [Applications](https://www.vobiz.ai/docs/applications) · [Missed call services](https://www.vobiz.ai/docs/blogs/what-is-a-missed-call-service) · [Signatures](https://www.vobiz.ai/docs/concepts/validating-callbacks) · [Prices](https://www.vobiz.ai/pricing/)
