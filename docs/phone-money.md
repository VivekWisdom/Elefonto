# What calls to ordinary phones cost the user

Built on 30 December 2026, and off. Nothing here was tried with the real Razorpay, and no money has moved. It works with `PHONE_MONEY=1` and the migration `phone_money`, only for the owner and accounts that the owner named. Without the setting nothing is read or written, and calls to phones go by the other limits alone.

**The prices are a proposal. The owner decides.**

## How it works

- Every account has minutes: from plans, and **10 free minutes** in each month of the calendar in India. What ends first is used first. Free ones end with the month.
- Before a phone rings, the most that the call may cost is set aside: an hour, or all that is left. Afterwards only what it took is used up. If nobody picks up, all of it is free again.
- With less than 5 minutes no call begins. The AI may speak for that long, and nobody can cut it off.
- A minute with the AI and a minute of the two alone count the same for the user. Each minute with the AI and each half minute of the two counts whole once it began, because it is billed to us like that.
- The two are cut off when what was set aside is used up. Whoever connects them has to do that: `phone_money.may_talk` says how long they have. If nobody does, it goes on at our cost, never at the user's (`phone_costs.over`).
- A press for the AI to ring them, and a call at a set time, count like any other (since 30 December 2026).
- An app call and a link cost no minutes. The owner is never held up, but is counted.

Everything counts once, however often and in whatever order it is told: late, twice, in pieces, after "nobody picked up". Of each part of a call the longest report counts. If no report ever comes, what was set aside is free again after its own length and 10 minutes.

The database decides, in one step with a lock on the account, so two calls at the same moment can't get the same minute. If it doesn't answer, nothing rings (503). The end of a call never waits for any of this, and neither does a stop or an emergency. `settle` returns `False` when it couldn't save: the route that was told of the end should then answer with an error, once everything else is done, so that the news comes again.

## The sum behind the prices

What a minute costs us, from `core/prices.py`, before GST:

| | For each | Together, for a minute |
|---|---|---|
| With the AI | ₹3.50 a minute that began, and ₹0.20 a half minute on the phone | **₹3.90** |
| The two alone | ₹0.35 a half minute that began, and ₹0.20 on the phone | **₹1.10** |

Nobody knows how much of a plan is spent with the AI. So the prices hold for the worst case: every minute with the AI, and 18 percent GST on it that we don't get back. Of a payment, GST (18 percent, if the owner has to pay it) and Razorpay's fee (2 percent, and GST on that) go away first.

| Minutes | Days | Price, with GST | What we keep | Cost at full use |
|---|---|---|---|---|
| 30 | 30 | ₹199 | ₹163.94 | ₹138.06 |
| 100 | 60 | ₹599 | ₹493.48 | ₹460.20 |
| 300 | 90 | ₹1,699 | ₹1,399.73 | ₹1,380.60 |

`test_no_plan_is_sold_below_what_it_costs_at_full_use` fails if a plan or a price breaks this, and another test compares this table.

**What the sum leaves out**
- The free minutes: up to ₹46.02 a month for each account, also for one that pays. Someone who uses up all of the small plan and all free minutes only with the AI costs us ₹20 more than what we keep of their payment.
- The last call of somebody who has no minutes left, if nobody cuts it off.
- The rent of the number, LiveKit, and what our own checks and recaps use at Sarvam.

**For the owner to decide: this is dear for people who mostly talk.** One minute with the AI and ten alone cost us about ₹18 with GST, and take 11 minutes, for which they paid ₹62 to ₹73. The prices are that high only because one minute is one minute. If a minute with the AI took four from the plan, a minute could be sold for about ₹1.60 and still never below cost. That needs other words on the screens, so it isn't built.

## Against misuse

Plain rules in `core/phone_money.py`. All of them answer `too_many_calls`, and nobody is told which.

| Rule | Limit |
|---|---|
| Calls at once, for one account | 1 |
| Different people rung in an hour | 6 |
| Calls of 15 seconds or less in an hour | 5 |
| In the 24 hours after the first payment | 60 minutes. The small plan can be used up |
| All accounts together, in a day in India | ₹5,000 of our own costs |

The last one is passed by a little, because calls that go on aren't cut off, and many can begin in the same second. The owner is told once on that day. A call whose end isn't known yet counts there as 5 minutes with the AI. The daily limit in rupees on `/admin` is another one, and both hold.

## Payments

We ask Razorpay for a payment link and send the browser there. Cards and accounts are typed on their page and never reach us, and we don't tell them who pays. Coming back to `/settings?bought=1` adds nothing: only Razorpay's signed message does (`POST /api/razorpay`), once, and only for the right amount, currency and link.

- **A refund** made at Razorpay takes back what isn't used yet, in the same part as the money, in steps of 30 seconds.
- **A deleted account:** its minutes go. The payment stays without anybody's name, and its calls stay for 40 days in the same way, to compare a month's bill.
- **For the owner to look into:** a payment with another amount, for an account that is gone, or a second one for the same link. It adds nothing, counts as a fault, and stands in `phone_payments.problem` (`wrong`, `nobody`, `twice`). Give the money back at Razorpay.
- **The switch on `/admin`** stops only buying. To switch all of it off, take `PHONE_MONEY` away, but only once no payment is under way: without it a message from Razorpay is refused.

## What the owner has to do

1. Decide on the prices, the free minutes and the limits, in `core/phone_money.py`. After a change, copy the sum into the table above.
2. Ask an accountant whether GST has to be paid and shown on a bill, and somebody who knows telecom law whether minutes for phone calls may be sold like this in India. **We checked neither.**
3. Open an account at Razorpay and finish their identity check. Begin in test mode.
4. In Razorpay's dashboard, make a key. Put its two halves on the server as `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.
5. Think of a long secret (`openssl rand -hex 32`), and put it on the server as `RAZORPAY_WEBHOOK_SECRET`.
6. In the dashboard under Webhooks, add `https://<our address>/api/razorpay` with that secret and two events: `payment_link.paid` and `refund.processed`.
7. Leave "the customer pays the fee" off. With it, another amount would arrive, and nothing would be added.
8. Run the migration, then set `PHONE_MONEY=1`.
9. In test mode, buy a plan, look at Settings, give half of it back, and look again. Then send one of the messages a second time from the dashboard: nothing may change.
10. Only then the live key, with a webhook and a secret of its own.

## Comparing with the bill

Calls whose end was never told are the only difference there can be. This finds them, with those that nobody picked up:

```sql
select id, started_at, way from phone_costs where settled_at is null and held_until < now();
```

## How it was tested

- `scripts/busy_phones.py` plays a day of 100,000 families in under a minute, with a made-up database, provider and Razorpay. At the peak 3,909 calls went on at once. The provider has its own rules for its bill, reports late, twice, in pieces, or never, and is down for 45 minutes. After asking it for the calls it never reported, the two bills differ by 0 paise. Nobody used more than they had, nothing counted twice, nobody was rung after a stop, and four kinds of misuse were held to the limits. A small day runs with the tests.
- The functions ran on a real Postgres 16 on our own computer (`tests/test_phone_money_sql.py`, by hand): the same random life on both databases, forty calls at the same moment, twelve connections at once, and a payment, its refund and a deleted account at the same time. The whole chain of migrations ran there too, but for one that needs an extension we didn't have.

**Not shown:** how fast Supabase is with 3,500 calls at once, and anything at the real Razorpay or Sarvam.

## Not confirmed

Razorpay's pages couldn't be opened from here. What we know of them is from search results of their docs on 30 December 2026.

| Read in those results | Not confirmed |
|---|---|
| A link takes an amount in paise, a currency, a `reference_id` of at most 40 letters, `expire_by`, `notify`, `callback_url` with `callback_method: get` | How soon a link may end at the earliest. We ask for a day |
| `payment_link.paid` has the link, the payment (`captured`) and the order | That every such payment is `captured`. If one isn't, nothing is added and the owner is told |
| `X-Razorpay-Signature` is an HMAC-SHA256 of the raw body | |
| Messages can come twice, and in any order. After anything but a 2xx they come again for 24 hours | That they give up on an answer after 5 seconds, and that they switch off a webhook that fails for long |
| `refund.processed` has the refund with its `payment_id` and `amount` | |
| 2 percent and GST on cards and UPI | That it is the same for payment links. Some cards cost 3 percent, which makes the large plan lose money at full use |

About the provider:
- Whether the half minutes on the phone begin anew when the two are connected. We count both parts by themselves, so our sum can be ₹0.20 too high for a call.
- `settle` can't know whether the two were connected through an address (₹0.35) or the user's own phone (₹0.40). We count ₹0.35.
- What our own line and WhatsApp cost a minute. **We count them like a call by Sarvam's agent, which is a guess.** The sum above holds only for the agent.
