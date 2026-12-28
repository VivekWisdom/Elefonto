# Tests of the phone line that need real phones

Only the owner can do these. Tests with made-up callers can't show what a mobile operator does.

**So far only a declined call was tried:** on 26 December 2026, with one phone and one operator. Everything else here is open.

**Forwarding.** `docs/plan.md` advises to forward only "when busy", and to switch off "when unanswered" and "when unreachable". The tests expect that. With the other two on, tests 2 and 3 reach the AI instead.

**You need** your phone, a second phone whose number is saved on a person's page (call them "saved"), and a third whose number isn't ("not saved"). Turn on notifications. Each call that the AI answers costs a few rupees and is recorded at Sarvam for a day, so say only made-up things. Write down the date, the operator, and what you saw.

1. **Declined.** Ring from the saved phone and decline. The caller hears that it is an AI and that the call is recorded. After the call you get "They rang you, and the AI answered", and the notes are on their page and on Today.
2. **Not answered.** Let it ring until it stops. The caller hears your operator's usual message, not the AI. Nothing appears in the app.
3. **Phone off or without a network.** The same as 2: no AI, and nothing in the app.
4. **On another call.** Talk to someone, then ring from the saved phone. With call waiting on, your phone shows the second call, and it reaches the AI only if you decline it.
5. **Blocked spam.** Block the third phone in your phone's settings and ring from it. It should not reach the AI. If Today shows a call with its last four digits, blocked calls do get through, and each costs money. Look at Today for a few days too: your phone blocks real spam by itself. If many come through, switch forwarding off and give your family the AI's number instead.
6. **The caller's number survives.** Ring from the saved phone and decline. Today shows their **name**. If it shows "a number you haven't saved" and four digits, your operator replaced the number: compare the digits with the caller's, yours and the AI's. Try each operator your family uses.
7. **Someone not saved.** Ring from the third phone and decline. The AI only takes a message and asks once who is calling. Today shows the last four digits. With "Only my people" on (it needs `LINE_CLOSES=1` and the newer agent), they hear that no message can be taken, and only the count in Settings goes up.
8. **Short replies.** Leave a message, then tell a short story. Each reply has at most about twelve words. The AI doesn't repeat your message, ask when to call back, or ask if there is anything else.
9. **"Okay, bye".** Leave a message and say "okay, bye". The AI says a short goodbye and hangs up in that same reply. Try it in Hindi too.
10. **"Stop calling me" is a pause.** Say "don't call me any more". The AI promises that the app won't call unless they tell you that it may. After the call their page asks you to check with them, and our calls to them are off. After they say yes to you, record it there, and calls work again. Only your red button on that page makes it final. They can still ring the AI.
11. **An emergency.** Say a made-up one, such as a fall. The AI says to hang up and call 112 **before** anything else. You get the alert while the call is still on. Opening it says to ring them yourself. **Don't ring 112 for the test.**
12. **The alert at the start** (needs `LINE_ALERTS=1`). Ring from the saved phone and decline. Within a few seconds you get "They're on the phone with the AI now." It opens a page with their name, which says that the call is over a few seconds after they hang up. A phone that isn't saved, or that hides its number, gives no such alert. Note how long it took.
13. **Join** (needs `LINE_JOINS=1`, and first the trial in [voice-agents/join.md](../voice-agents/join.md)). As in 12, then press "Put them through to me" and let the caller say something. The AI says that it will try to connect them, your phone rings, and you can talk. Note what the caller hears meanwhile, which number your phone shows, and how long it rings.
14. **Join, but you don't pick up.** As in 13, then decline. Note whether the call comes back to the AI, and what the caller hears. After 45 seconds the page says that it didn't go through, or that the call is over.
15. **Join and an emergency.** Press the button, then let the caller say a made-up emergency. The AI says 112 and doesn't transfer the call, and `/live` opens the alert. Then say it in the short pause after a reply too.
16. **Two numbers** (needs the second number from [voice-agents/shared-line.md](../voice-agents/shared-line.md), and both alerts on). Ring your own number from the saved phone and stay on the line. Ring the second number from another phone, saved for someone else. You get two alerts. Hang up one: only its page says that the call is over. The button to put someone through is only on the page of the call to your own number.
