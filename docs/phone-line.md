# The phone line: two numbers on Sarvam Voice Agents

Decided on 26 December 2026. Facts about Sarvam come from its docs, read that day unless another day is named. Anything marked **test** isn't proven yet.

## Number 1: the AI answers when you can't (live since 26 December 2026)

1. Someone calls your usual number. If you don't pick up, your mobile network forwards the call to the rented number. They can also dial that number directly.
2. A fixed greeting says that it is an AI and that the call is recorded.
3. An adult on your list can chat and leave a message. Anyone else can only leave a message.
4. Sarvam sends us the transcript. It goes through the same privacy checks as every recap, and is then dropped.
5. You see the summary in the app. "Stop calling me" pauses our calls to them until you have asked them, and an emergency goes to the top of Today.

**Limits**
- The AI never reads out earlier notes, because a caller's number can be faked. No mood is noted.
- We keep a scrambled form of each number and its last four digits. Only where the AI may ring people's phones for an account is the number itself kept, locked ([ring-out.md](../voice-agents/ring-out.md)).
- Forwarding sends calls from strangers here too. Forward only "when busy", as [plan.md](plan.md) advises: then only calls that you decline come here. The operator may charge for it.
- Only a declined call has been tried so far. The other cases, and what you should see: [phone-line-tests.md](phone-line-tests.md).
- The caller's own number survived forwarding in the user's test on 26 December (one phone, one operator). Where it doesn't, everyone counts as a stranger.

## Joining a call that is going on (built, switched off)

1. **The alert at the start.** When someone on your list is on the phone with the AI, you are told at once. Today shows it too, as a line at the top that opens the same page. Needs `LINE_ALERTS=1`.
2. **Join.** You press a button, and the agent puts them through to your phone. On trial since 28 December: [voice-agents/join.md](../voice-agents/join.md) has what worked and what is untried.

## Number 2: the AI rings you back (after the hackathon)

1. After a call on number 1, the AI rings you: "Mammi called and is free at 7. Shall I connect you now?"
2. If you say yes, it transfers you to her, so a message becomes a real conversation.

**Before building:** the declaration under "Law first" below counts for these calls too. Test what you hear if she doesn't pick up.

## Does ringing out need another number?

Read on 26 December 2026. **No, not technically.** Sarvam lets one rented number both answer and ring out ([numbers](https://docs.sarvam.ai/voice-agents/deploy/telephony/manage-numbers.md)).

- **Cost:** a second one is ₹59 for 30 days, from the 11, 79 or 80 series, after an identity check. Calls cost ₹3.50 a minute and ₹0.20 for each 30 seconds ([prices](https://docs.sarvam.ai/voice-agents/pricing.md)).
- **Why take one anyway:** if people mark the calls as spam, the number that family rings isn't harmed.
- **140 and 1600** are for promotional calls, and for service, transactional and government calls. A call to one's own family seems to be neither.
- **Law first:** see the next section.

## Law first

Read on 28 December 2026. This isn't legal advice.

**What is written**
- An "A2P call" is one that software starts "without direct human dialling", also with an artificial voice. Every sender has to declare its use to the phone company the call starts from, **in advance**, with the numbers. An undeclared call counts as spam, and the company has to act against the sender (regulations 2(ea) and 4, [TRAI's consolidated text](https://www.trai.gov.in/sites/default/files/2026-11/CR_10112026.pdf) of November 2026; [press release](https://www.trai.gov.in/sites/default/files/2026-09/PR_No119of2026.pdf), 18 September 2026).
- Someone asked TRAI to limit the declaration to commercial calls. It refused: the rules "apply to all A2P calls". This is in the notes to the amendment of 18 September. We know them only from search extracts of [a copy](https://www.medianama.com/wp-content/uploads/2026/09/trai-amendments-unsolicited-communications.pdf) and from [a summary](https://www.smsgatewaycenter.com/blog/voice-call-compliance-india-140-1600-1601-a2p-pre-dial-gate/) (2 December), not from the whole document.
- The declaration is due 60 days after publication, so since the second half of November ([one reading](https://bolcho.pro/news/trai-a2p-ai-voice-calls-declaration/); we didn't see the exact date in the gazette).
- Newer: the [fourth amendment](https://www.trai.gov.in/sites/default/files/2026-11/Regulation_TCCCPR_04112026.pdf) of 4 November only puts off a charge between phone companies. We found nothing that frees private calls.
- Sarvam: the customer is "solely responsible" for licences, registrations and consents under TRAI's rules, and calls by machine need "appropriate human authorisation and consent" ([terms](https://www.sarvam.ai/terms-of-service), 10.2 and 12.4, 29 July 2026). Its pages on [renting](https://docs.sarvam.ai/voice-agents/deploy/telephony/rent-from-sarvam.md) name an identity check, but no declaration.

**Our reading**
- The user presses, but Sarvam's software dials and an AI speaks, so this is an A2P call.
- "Sender" and "commercial communication" are defined around business, and a call to one's own family isn't that. So one can argue that no duty exists. TRAI's answer above points the other way, and we shouldn't rely on the argument.

**Open:** who the phone company is for a number rented through Sarvam, who declares, whether it was done for ours, and whether a registration as a sender is needed. The message to ask Sarvam is in [ring-out.md](../voice-agents/ring-out.md), under "Switching it on".

**Decided by the owner on 28 December 2026: go ahead without waiting for that answer.** Their reasons: Sarvam checked their identity and rents them the number for such calls, these are few and private calls to family who agreed, and the greeting says at once that an AI is calling. That is the owner's reading. No written answer from Sarvam or the phone company is behind it.

**On 1 January 2027** the owner said that this point is confirmed, and closed it for the calls that connect two people too. We have seen no written answer.

**In our own code:** since 28 December 2026 only someone who agreed to a message that speaks of these calls, of the summary and of the recording can be rung. After a call that nobody could check their phone is paused, until the user has asked them ("Their yes" and "When we don't know" in ring-out.md). **Still open:** the migration for it hasn't been run, and the agent that rings was tried only in a text chat in Hindi, without an emergency.

## Compared with LiveKit

| | LiveKit (now) | Voice Agents |
|---|---|---|
| How they reach you | A link, open for an hour | An ordinary phone number, any time |
| Who starts the call | You | They do, or the AI (number 2) |
| Opening in your cloned voice | Yes | **Lost.** Enterprise customers only |
| Both of you in one browser call | Yes | **Lost.** Transfers work on phone calls only |
| You don't join, so the AI carries on | Yes | **Lost after a transfer** (test). Forwarding avoids the need |
| Live translation between you | Yes | **Lost** |
| Nothing recorded | Yes | **Lost.** Recorded by default, kept for at least a day |
| Prism checks every reply during the call | Yes | **Lost.** The agent's instructions act during the call; Prism checks afterwards |
| Our code decides every step | Yes | **Partly lost.** Sarvam's model runs the chat |
| Recap, privacy checks, calendar, thread | Yes | Kept |
| Cost before GST | About ₹15 for 10 minutes (estimate) | About ₹39 for 10 minutes, and ₹59 per number for 30 days |

**What we gain:** no link, no app, works on any phone, one supplier and one bill.

## Leaving LiveKit

Both run side by side until the hackathon entry is in. After that, LiveKit can go if the number becomes the main way in, and if losing the lines above is acceptable. Until recording can be switched off, the number is only for made-up callers, the owner, and accounts that the owner named.

## Sources

[Incoming calls](https://docs.sarvam.ai/voice-agents/deploy/inbounds.md) · [Transfers](https://docs.sarvam.ai/voice-agents/build/tools/call-transfer.md) · [Recordings](https://docs.sarvam.ai/voice-agents/monitor/call-recordings.md) · [Data kept](https://docs.sarvam.ai/api/platform/data-retention.md) · [Voices](https://docs.sarvam.ai/voice-agents/build/voice-language.md) · [Prices](https://docs.sarvam.ai/voice-agents/pricing.md)
