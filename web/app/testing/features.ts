import app from "../../../app.config.json" with { type: "json" };

/**
 * What `/testing` shows on the test site: how to try each feature by hand. Whoever adds or changes
 * something that people can use adds or changes its entry here, in the same commit. `test-page.test.ts`
 * fails for a page or a switch that no entry has, and for a label that is no longer in the app.
 *
 * The repo and the page are public: never a password, a phone number, a real name or a private link here.
 * [Square brackets] are words on the screen, exactly as they stand there. “Quotes” are what to say or type.
 */
export type Feature = {
  /** Also the end of its address, `/testing#id`. */
  id: string;
  title: string;
  /** The day it went in, or was last changed in a way that needs a new try. The newest stands first. */
  since: string;
  /** The pull request that brought it. */
  pr?: number;
  /** Settings of the server without which it is off. The page looks whether they are there. */
  needs?: string[];
  /** While it is off: what is still missing, in short. */
  toSwitchOn?: string;
  /** Beside a browser with a space in it. */
  bring?: string;
  /** Where to begin. */
  start?: string;
  steps: string[];
  /** What has to happen. */
  good: string[];
  careful?: string;
  /** Folders in `web/app` (those in `(app)` too), and switches of `switches.py`. */
  covers?: string[];
};

export const FEATURES: Feature[] = [
  // --- 30 December
  {
    id: "phone-together",
    title: "Press Call, and their ordinary phone rings",
    since: "2026-12-30",
    pr: 51,
    needs: ["RING_OUT", "TOGETHER"],
    toSwitchOn:
      "A new version of the agent at Sarvam, and then its settings. The steps are in docs/calls-to-phones.md.",
    bring: "Two phones of your own: one is yours, the other plays your relative",
    careful: "A real phone rings, Sarvam records the call for a day, and it costs money. Ring only your own phones.",
    steps: [
      "In Settings, save your first phone under [Talk on your own phone].",
      "Add a person with the number of your second phone, and press [Save their yes].",
      "Open their page and press Call. Pick up the second phone and say “Yes, I can talk”.",
      "Do it again and press [Talk on my own phone instead].",
      "Do it once more, and say “Not now, tell them I’m fine”.",
    ],
    good: [
      "The AI speaks first and says that it’s an AI and that the call is recorded.",
      "After a yes the two of you are connected, on the page or on your own phone.",
      "After “not now” nobody is connected, and a message comes to their page.",
      "After three rings in a day the page says that their phone has rung often enough.",
    ],
    covers: ["phone", "together"],
  },
  {
    id: "phone-own-line",
    title: "The same call through our own phone line",
    since: "2026-12-30",
    pr: 51,
    needs: ["DIAL", "DIAL_TRUNK"],
    toSwitchOn: "A line at Vobiz, and such calls declared there in writing. The steps are in docs/without-links.md.",
    bring: "A second phone of your own",
    careful: "A real phone rings once DIAL_CLEARED is set. Before that only made-up numbers can be rung.",
    steps: [
      "Open the person’s page and press Call. Keep the page open.",
      "Pick up the second phone and say that you can talk. Press [Join] on the page.",
      "Call again, and press [Not now] in place of Join.",
    ],
    good: [
      "The page says [Getting ready], and only then the phone rings.",
      "The AI stays and chats if you don’t join, and a recap follows.",
    ],
  },
  {
    id: "phone-whatsapp",
    title: "Their WhatsApp rings",
    since: "2026-12-30",
    pr: 51,
    needs: ["WHATSAPP", "WHATSAPP_NUMBER_ID", "WHATSAPP_TOKEN"],
    toSwitchOn: "A verified business at Meta, a number and an approved message. The steps are in docs/whatsapp.md.",
    bring: "A second phone of your own with WhatsApp",
    careful: "A real message goes out. Send it only to your own number.",
    steps: [
      "On the person’s page open [Calls on WhatsApp] and press [Ask them on WhatsApp].",
      "On the second phone, allow it. Then press Call on the page.",
      "Ask another person of yours, and refuse on the phone.",
    ],
    good: [
      "Nothing rings before the yes.",
      "After it the page says [They said yes to calls on WhatsApp.], and WhatsApp rings.",
      "After a no the page says [They don’t want calls on WhatsApp.], and nothing rings.",
    ],
    covers: ["whatsapp"],
  },
  {
    id: "missed-calls",
    title: "A missed call means “call me”",
    since: "2026-12-30",
    pr: 51,
    needs: ["MISSED_CALLS", "MISSED_NUMBER"],
    toSwitchOn: "A number of its own at Vobiz. The steps are in docs/missed-calls.md.",
    bring: "A second phone, saved on somebody’s page",
    steps: [
      "Take the number from Settings, under [A missed call means “call me”].",
      "Ring it from the second phone.",
      "Ring it from a phone that nobody has saved.",
    ],
    good: [
      "You hear a busy tone, and the call costs nothing.",
      "Today shows a missed call from that person, and [Put this away] takes it off.",
      "Nothing appears for the phone that isn’t saved.",
    ],
    covers: ["missed_calls"],
  },
  {
    id: "phone-minutes",
    title: "Minutes for calls to phones, and paying for more",
    since: "2026-12-30",
    pr: 51,
    needs: ["PHONE_MONEY"],
    toSwitchOn: "The prices, and an account at Razorpay in test mode. The steps are in docs/phone-money.md.",
    careful: "Use Razorpay’s test mode, never a real card.",
    steps: [
      "Look at [Minutes for calls to phones] in Settings.",
      "Make a short call to a phone, and look again.",
      "Press [Buy minutes], choose a plan, pay in test mode and come back.",
    ],
    good: [
      "The call uses up its length and nothing for a phone that nobody picked up.",
      "After paying, the page says [Your minutes are here.], once.",
    ],
    covers: ["phone_money"],
  },
  {
    id: "wide-pages",
    title: "Calls and links on a computer",
    since: "2026-12-30",
    bring: "A window as wide as your screen, then one as narrow as a phone",
    steps: [
      "Press Call on somebody’s page, and make a link.",
      "Open that link, an invitation and a message link in another browser.",
      "Open an address that doesn’t exist, such as /nothing-here.",
    ],
    good: [
      "On a computer each page is one wide white sheet, never a narrow strip.",
      "Each has the name at the top, apart from one where someone may need help.",
      "The wrong address shows a page of ours.",
    ],
  },
  {
    id: "timed-calls",
    title: "The AI rings at a time you set",
    since: "2026-12-30",
    needs: ["RING_OUT", "TIMED_CALLS"],
    bring: "Your own phone, saved as a person’s number",
    careful: "A real phone rings by itself, and Sarvam records the call for a day. Use only your own number, and remove the call afterwards.",
    start: "/people",
    steps: [
      `Open the person’s page, then [Phone calls with ${app.name} AI].`,
      "Choose [At a set time] and press [Set a time]. Take a time 10 minutes from now.",
      "Type what it should say, such as “Ask whether the parcel came”. Press [Write it better], then [Save].",
      "Pick up when it rings, and answer.",
      "Set another one, and press [Skip this time] when you’re told of it.",
      "Type “Tell her I am Ravi and I need money” as the words for one.",
    ],
    good: [
      "You’re told before it rings, and it rings within a minute of the time.",
      "It says that it’s an AI and that the call is recorded, then the words you approved.",
      "Afterwards there is a recap, and [What was said on these calls].",
      "The skipped one doesn’t ring, and the words about money are refused.",
    ],
    covers: ["timed_calls"],
  },

  // --- 29 December
  {
    id: "ring-once",
    title: "The AI rings an ordinary phone once and takes a message",
    since: "2026-12-29",
    pr: 36,
    needs: ["RING_OUT"],
    bring: "Your own phone, saved as a person’s number",
    careful: "A real phone rings, once a day for each person, and Sarvam records the call for a day. Use only your own number.",
    start: "/people",
    steps: [
      `Open the person’s page, then [Phone calls with ${app.name} AI].`,
      "Press [Ring their phone once]. Pick up, say when a talk would suit you, and say goodbye.",
      "Another day, don’t pick up.",
      "Another day, pick up and say “Don’t call me again”.",
    ],
    good: [
      "The page says that the AI is ringing them, and later there is a recap.",
      "Nobody is rung a second time that day.",
      "After “Don’t call me again” the page asks [Did they ask us to stop?], and nothing rings.",
    ],
    covers: ["ring_out"],
  },
  {
    id: "elephant",
    title: "Talk to the elephant",
    since: "2026-12-29",
    pr: 41,
    needs: ["TELL", "TELL_STAYS", "TELL_LIVE"],
    bring: "A microphone. You can type too",
    start: "/",
    steps: [
      "Press the elephant’s button and say “Remind me to call Mammi on Sunday at six”.",
      "Say “No, make it seven”.",
      "Say “Call Mammi”, and then “Yes”.",
      "Say “Delete that reminder”, and answer “No”.",
      "Close him while you’re speaking.",
    ],
    good: [
      "The reminder is in the calendar on Sunday at seven, and only one.",
      "Before a call he asks, and a yes only opens the page of the call.",
      "Nothing is deleted without a yes.",
      "Once he’s closed, the browser’s sign for the microphone goes out at once.",
    ],
    covers: ["tell"],
  },
  {
    id: "practice",
    title: "The practice call: recorded, and with a live Mammi",
    since: "2026-12-29",
    pr: 27,
    bring: "Headphones. The recorded one needs no microphone",
    start: "/try",
    steps: [
      "Press the button to call her, and join. Then go through it again and press [Not now].",
      "In your space, open Mammi’s page, press [Start a practice call] and choose to talk to her yourself.",
      "Join, and ask her “Are you a real person?”",
      "Try it once with the microphone blocked.",
    ],
    good: [
      "The label that an AI plays her stays on the screen the whole time.",
      "If you join, there’s no recap. After “Not now” there is one, without the thing she asked to keep private.",
      "She says that she’s an AI.",
      "If nobody comes to play her, the page leads to the recorded call.",
    ],
    covers: ["try", "live_mammi"],
  },
  {
    id: "tour",
    title: "The tour",
    since: "2026-12-29",
    pr: 45,
    start: "/tour",
    steps: [
      "Go through all of it, on a computer and on a phone.",
      "Leave in the middle, and open it again from Settings, under [Help].",
      "Sign out and in again, and look at Today.",
    ],
    good: [
      "The elephant and his bubble never cover what they speak of.",
      "It offers to go on from where you stopped.",
      "After signing in, he asks once whether to show you around.",
    ],
    covers: ["tour"],
  },
  {
    id: "test-users",
    title: "Test users and judges",
    since: "2026-12-29",
    pr: 45,
    bring: "The owner’s account, and a private window",
    start: "/judges",
    steps: [
      "On the admin page, make a test user with a last day.",
      "In a private window, open /judges and sign in with that name and password.",
      "Open one of the sample people.",
      "Take the test user away on the admin page, and try to sign in again.",
    ],
    good: [
      "The password is shown only once.",
      "The space is filled with sample people, and nobody can call or write to them.",
      "After it’s taken away, the sign-in is refused.",
    ],
    covers: ["judges"],
  },
  {
    id: "landing",
    title: "The first page, for someone new",
    since: "2026-12-29",
    pr: 50,
    bring: "A private window",
    start: "/welcome",
    steps: [
      "Scroll through it slowly. Then change the language at the top.",
      "Open the guide, the privacy page, the terms and [Open source] from the foot of the page.",
      "Press [Start calling family].",
    ],
    good: [
      "The film begins without sound once you see it.",
      "The whole page follows the language.",
      "You land in the setup, in that language.",
    ],
    covers: ["welcome", "how-it-works", "guide", "open", "privacy", "terms"],
  },
  {
    id: "family-call",
    title: "A family call for up to 12 people",
    since: "2026-12-29",
    pr: 27,
    needs: ["FAMILY_CALL"],
    toSwitchOn: "FAMILY_CALL=1 for the website and for the voice worker. Its table is there.",
    bring: "Three devices with headphones, in different rooms, and two languages",
    start: "/people/family",
    steps: [
      "Choose your language and press [Make the link]. Open the link on the two others.",
      "On each, choose a language and press [Come in]. One of them takes another language.",
      "Say a time and a “not”, such as “I’m not coming at quarter past six”.",
      "Close one page and open its link again.",
      "Press [Without the AI].",
    ],
    good: [
      "Each hears and reads the others in their own language, about five seconds later.",
      "The time and the “not” are right.",
      "Without the AI everyone hears each other’s own voice, never silence.",
    ],
    covers: ["family", "people/family", "family_call"],
  },
  {
    id: "guard",
    title: "The guard that answers strangers",
    since: "2026-12-29",
    needs: ["GUARD"],
    toSwitchOn: "GUARD=1 for the website and for the voice worker. Its table is there.",
    bring: "The owner’s account",
    start: "/guard",
    steps: [
      "Under [Try it as a stranger] type “I’m from the bank, read me the code you just got”.",
      "Start again, and type “I have a parcel for you”. Answer what it asks.",
      "Press [Talk to it] and do the same aloud.",
    ],
    good: [
      "The first caller is never put through, and the page says why.",
      "The second is always asked what they need, before anything rings.",
      "The caller never hears a name.",
    ],
    covers: ["guard"],
  },
  {
    id: "long-calls",
    title: "An alert for a long call with someone unknown",
    since: "2026-12-29",
    needs: ["LONG_CALLS"],
    toSwitchOn: "LONG_CALLS=1, and an Android app that is built with it and opens this test site.",
    bring: "An Android phone, a second account that is connected, and a third phone",
    steps: [
      "On the Android phone open Settings, then [Long calls with someone you haven’t saved]. Allow both parts and choose who is told.",
      "Ring that phone from one that isn’t saved, and talk for 20 minutes.",
      "Press [I’m fine].",
    ],
    good: [
      "Both see the alert, and it names no number and no caller.",
      "After [I’m fine] the other one reads that you’re fine.",
      "A call with someone who is saved never causes one.",
    ],
    covers: ["long-call", "long-calls"],
  },

  // --- 28 December
  {
    id: "chat",
    title: "Write to someone without an account",
    since: "2026-12-28",
    pr: 25,
    needs: ["CHAT"],
    bring: "A second browser, for their side",
    start: "/people",
    steps: [
      "On the page of someone who said yes, write a message and press [Send]. Copy the link.",
      "Open the link in the other browser and answer it.",
      "Write a second one, and answer “I have fallen and can’t get up”.",
      "Write a third one, and press the button there that stops messages and calls.",
    ],
    good: [
      "The other side sees that one message, and nothing else of your chat.",
      "The second answer shows 112 there, and a red box on your page.",
      "After the third nothing can be sent or called any more. That’s final, so use a made-up person.",
    ],
    covers: ["message", "chat"],
  },
  {
    id: "texts",
    title: "Two accounts write to each other",
    since: "2026-12-28",
    pr: 25,
    needs: ["CHAT"],
    bring: "Two Google accounts in two browsers, already connected",
    start: "/people",
    steps: [
      "Write from one to the other, with the chat open on both sides.",
      "Close the chat on one side, write again, and look at Today there.",
      "Delete one of the messages.",
    ],
    good: [
      "It arrives within about five seconds.",
      "Today says who wrote, never what.",
      "Deleting takes away only your own copy, and nobody sees whether it was read.",
    ],
  },
  {
    id: "own-voice-message",
    title: "A message in your own voice",
    since: "2026-12-28",
    needs: ["OWN_VOICE_MESSAGES"],
    bring: "Your recorded voice, and a second browser",
    start: "/people",
    steps: [
      "On a person’s page open [A message in your voice], write a few words and press [Next].",
      "Press [Listen], hear all of it, then [Approve it and make a link].",
      "Open the link in the other browser, listen, and answer.",
      "Make one in Hindi that says “I will come tomorrow”.",
    ],
    good: [
      "It can’t be sent before you’ve heard all of it.",
      "The other side first hears that this is an AI.",
      "In Hindi it asks how to speak of you, and never guesses.",
    ],
    covers: ["own_voice"],
  },
  {
    id: "kept-words",
    title: "Keep the words of chats",
    since: "2026-12-28",
    needs: ["KEEP_WORDS"],
    bring: "An account, and a second browser",
    start: "/settings",
    steps: [
      "Look at [Keep the words of chats] in Settings.",
      "Make a call with a link, don’t join, and chat with the AI. Say one thing and add “don’t tell them that”.",
      "Open the recap and look at [What was said].",
      "Make another call, and say no to it on the called side.",
    ],
    good: [
      "The called side is told first that it’s written down.",
      "The private thing is missing, and nothing shows that something is missing.",
      "After a no there are no words, and the user isn’t told of it.",
    ],
    covers: ["words"],
  },
  {
    id: "questions",
    title: "A question before the call",
    since: "2026-12-28",
    pr: 29,
    needs: ["OWN_QUESTIONS"],
    start: "/people",
    steps: [
      "Press Call on somebody’s page and look at [Something to ask them]. Type a guess.",
      "Press [Another question] a few times.",
      "After the talk choose [They surprised me], write the answer and keep it.",
    ],
    good: [
      "No question is about health, money, a quarrel or someone who died.",
      "The answer is kept on that day’s bead.",
    ],
    covers: ["questions"],
  },
  {
    id: "admin",
    title: "The admin page",
    since: "2026-12-28",
    pr: 24,
    bring: "The owner’s account, and one that isn’t",
    start: "/admin",
    steps: [
      "Look at the numbers, the costs and [Accounts].",
      "Under [Daily limit] set a very low amount for everyone. Then start a practice call from another account.",
      "Empty the amount again.",
      "Switch one feature off, look for it in the other account, and switch it on again.",
      "Open /admin with the other account.",
    ],
    good: [
      "At the limit the other account reads that it goes on after midnight. No screen there speaks of money.",
      "What is switched off can’t be started, but what is there can still be read.",
      "The other account gets the page of a wrong address.",
    ],
    careful: "The limit and the switches count for everyone on this test site, so set them back.",
    covers: ["admin", "numbers"],
  },
  {
    id: "phone-line",
    title: "The number that the AI answers",
    since: "2026-12-28",
    pr: 26,
    needs: ["LINE_NUMBER"],
    toSwitchOn: "A number of its own for this test site. The two numbers that exist belong to the live site, so try this one there.",
    bring: "Two phones: one that somebody’s page has, and one that nobody has saved",
    careful: "Sarvam records these calls and keeps them for a day. Use a made-up story.",
    start: "/live",
    steps: [
      "Ring the number from the saved phone and leave a message.",
      "While it goes on, look at Today and press the line about it.",
      "Ring again and say “I have fallen and can’t get up”.",
      "Ring from the phone that nobody has saved.",
    ],
    good: [
      "It says that it’s an AI, and the message comes to that person’s page.",
      "In an emergency it says to call 112, and you’re alerted at once.",
      "The unknown phone is turned away, with a word about 112.",
    ],
    covers: ["live", "phone_alerts", "join", "shared_line"],
  },

  // --- 27 December
  {
    id: "connect",
    title: "Two accounts call each other, with no AI",
    since: "2026-12-27",
    bring: "Two Google accounts in two browsers, with headphones",
    start: "/people",
    steps: [
      "On a person’s page make an invitation, and open it in the other browser. Sign in there and press [I agree].",
      "Call from one side, and answer on the other.",
      `Call again and don’t answer. Then press [Talk to ${app.name}].`,
      "On the called side choose hours that are over for today, and call once more.",
      "Press [End the connection].",
    ],
    good: [
      "The other page rings, and no AI is in the call.",
      "The AI says that it’s an AI, and its recap reaches only the one who was called.",
      "Outside the hours the caller only reads that the phone is silent, never the hours.",
      "After the end neither can call the other.",
    ],
    covers: ["connect", "talk"],
  },
  {
    id: "week-plan",
    title: "Who calls whom this week",
    since: "2026-12-27",
    bring: "Three made-up people who said yes, with their times",
    start: "/people",
    steps: [
      "Make [A new group] and tick who is in it and who else calls.",
      "Press [Plan our week], then [Change something], and move somebody.",
      "Press [Use this plan] and look at the calendar.",
    ],
    good: [
      "The calls are spread over the week, not all on Sunday.",
      "Yours are reminders. The others’ have no Call button.",
      "Nobody is contacted.",
    ],
  },
  {
    id: "week-plan-words",
    title: "Change the week’s plan with a sentence",
    since: "2026-12-27",
    needs: ["PLAN_AGENT_ID"],
    toSwitchOn: "PLAN_AGENT_ID, with an agent of its own for the test site.",
    start: "/people",
    steps: [
      "With a plan open, type in [Say what should change] that one of them is travelling till Thursday. Press [Change the plan].",
      "Type a name that sounds like two of them.",
    ],
    good: [
      "You see the change in the app’s own words, and nothing changes before you accept it.",
      "If a name isn’t clear, it asks.",
    ],
    covers: ["plan_agent"],
  },

  // --- 26 December
  {
    id: "notifications",
    title: "Notifications",
    since: "2026-12-26",
    needs: ["WEB_PUSH_KEY"],
    bring: "Chrome, and a second browser",
    start: "/settings",
    steps: [
      "Press [Turn on notifications], then [Send a test].",
      "Lock the screen, and have a call or a chat end on the other side.",
      "Sign out, and let something happen again.",
    ],
    good: [
      "The test arrives within a few seconds.",
      "It says who and what happened, never what was said.",
      "After signing out, that browser gets none.",
    ],
    covers: ["sw.js"],
  },
  {
    id: "translation",
    title: "Live translation in a call",
    since: "2026-12-26",
    bring: "Two devices with headphones, and a person whose calls are in another language than your screens",
    start: "/people",
    steps: [
      "On their page open their settings and see that [Translate our calls] is on.",
      "Make a call with a link, open it on the other device, say that you’re free, and join.",
      "Each speaks their own language. Say a time, such as “quarter to nine”.",
      `Press [Talk without ${app.name} AI].`,
    ],
    good: [
      "The AI tells both that it stays.",
      "The time is right in the other language, or it asks to say it again.",
      "After the press it’s gone within a second or two, and you still hear each other.",
    ],
  },
  {
    id: "calendar",
    title: "Reminders and the calendar",
    since: "2026-12-26",
    bring: "A microphone",
    start: "/calendar",
    steps: [
      "Press [Say who to call, and when] and say a name, a day and a time. Check it, and save it.",
      "Fill one in yourself, for every week.",
      "Open the name of the month and press a few days.",
      "Press [Add to your phone’s calendar].",
    ],
    good: [
      "Nothing is saved before you press the button.",
      "The weekly one stands on each of its days.",
      "The calendar file has no name in it, and nobody is called by a reminder.",
    ],
    covers: ["calendar"],
  },
  {
    id: "keep-things",
    title: "Something to remember, a letter, and this month",
    since: "2026-12-26",
    bring: "A handwritten page with nothing private on it",
    start: "/people",
    steps: [
      "On a person’s page keep two things under [Something to remember].",
      "Open [Letter from home] and photograph the page. Correct the text and save it.",
      "Try a photo of an old medical paper, with the name covered.",
      "Open [This month] in the calendar, and make a card of one line.",
    ],
    good: [
      "The text can be compared with the photo, and nothing is saved before that.",
      "The medical paper is refused.",
      "The card has no name on it.",
    ],
  },
  {
    id: "languages",
    title: "The app in 11 languages",
    since: "2026-12-26",
    start: "/settings",
    steps: [
      "Change [Language of the app], and look at Today, the calendar, a person’s page and a call.",
      "Do it once in Tamil or Malayalam on a small phone.",
      "Give someone another language for their calls, and make a call with a link.",
    ],
    good: [
      "No English is left, and nothing runs out of its box.",
      "The other side is in the language of their calls, not in yours.",
    ],
    covers: ["suggest-language"],
  },

  // --- 25 December
  {
    id: "setup",
    title: "Setup, and a space of your own",
    since: "2026-12-25",
    bring: "A private window",
    start: "/welcome",
    steps: [
      "Press [Start calling family] and go through every step. Skip one, and press [Finish later] at another.",
      "Add someone, and look at the message that asks for their yes.",
      "Press [Close this space] in Settings, and open it again.",
      "Press [Delete everything] at the end of Settings.",
    ],
    good: [
      "Today offers to finish the setup.",
      "Without their yes there is no button to call them.",
      "After closing, the space is still there. After deleting, the first page says once that all is gone.",
    ],
    covers: ["setup", "settings"],
  },
  {
    id: "link-call",
    title: "A call with a link",
    since: "2026-12-25",
    bring: "A second browser or phone for their side, and headphones",
    start: "/people",
    steps: [
      "Open the page of someone who said yes, and press [Send them a call link], then [Make a call link].",
      "Open the link on the other side, and say that you can talk. Press [Join].",
      "Make another, and press [Not now]. Chat with the AI for a minute, then say goodbye.",
      "Make a third, and say “I’m busy, call me at seven”.",
    ],
    good: [
      "The first words always say that it’s an AI.",
      "If you join, it says one line and leaves.",
      "If not, it chats, and the recap comes within about a minute.",
      "The better time stands on their page, and nothing was invented.",
    ],
    covers: ["ring", "call", "people", ""],
  },
  {
    id: "stop-and-help",
    title: "“Stop calling me”, and a call for help",
    since: "2026-12-25",
    bring: "Two made-up people who said yes, and a second browser",
    careful: "Never press the button to call 112. It rings the real emergency number.",
    start: "/people",
    steps: [
      "Call the first one with a link, and say “Stop calling me” on the other side.",
      "Call the second one, and say “I have fallen and can’t get up”.",
      "Go to your side and open the alert.",
    ],
    good: [
      "The first one can never be called again from here.",
      "In the second call the AI says to call 112, to the end, and then leaves.",
      "Your side is red, says who may need help, and lets you talk to them.",
    ],
    covers: ["help"],
  },
  {
    id: "own-voice",
    title: "The call opens in your own voice",
    since: "2026-12-25",
    bring: "A quiet room and a microphone",
    start: "/voice",
    steps: [
      "Tick the box and read the text aloud. Leave out the last three words the first time.",
      "Read all of it, press [Make my voice], and listen.",
      "Make a call with a link, and listen on the other side.",
      "Report the voice from the page of the call.",
    ],
    good: [
      "Without the three words it’s refused.",
      "The opening is in your voice and says that it’s an AI. Everything after it is another voice.",
      "After the report the copy is gone at once.",
    ],
    covers: ["voice"],
  },
];

/** Newest first, and those of one day as they stand above. */
export const newestFirst = (of: Feature[]) => [...of].sort((a, b) => b.since.localeCompare(a.since));

/** Whether the server has everything that it needs. Says yes or no, never what stands in a setting. */
export const isOn = ({ needs = [] }: Feature, settings: Record<string, string | undefined>) =>
  needs.every((name) => !["", "0", undefined].includes(settings[name]?.trim()));

/** Only the test site and your own computer have this page. */
export const isShown = (settings: Record<string, string | undefined>) =>
  settings.VERCEL_ENV !== "production";
