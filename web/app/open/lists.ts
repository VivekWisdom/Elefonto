/** Copied from the README, where each is explained. `open.test.ts` compares them. */

export const RULES: string[] = [
  "Every call opens with a fixed line that says it's an AI. No model writes or skips it.",
  "Nobody real is called without recorded consent. Calls can come at any time. People with their own account can choose hours, and are never rung outside them. For anyone else the user notes what suits them, and the app asks before calling at another time.",
  "A week plan has only adults who said yes to calls, and changes nothing in the calendar until you choose it.",
  "A reminder never calls anyone. Someone who said \"stop calling me\" drops out of the calendar.",
  "Where calls at set times are switched on, the AI rings only someone who said yes to exactly that, once a day at most, and the user approves every word beforehand. Where such a call can bring the user in, it asks whether they are free, and only one press of the user's connects the two, never after a stop or a call for help. A stop ends them and deletes the number.",
  "Calling outside the times that suit them needs the user to confirm first.",
  "\"Stop calling me\" blocks later calls, and the user can't undo it. Said on the phone line, where nobody can ask whether they meant it, or when we aren't sure enough that we heard it right, it pauses our calls until the user has asked them.",
  "Every reply is read for a stop request and an emergency. If Prism doesn't answer, Sarvam 105B and word lists in 11 languages look at it instead, and Prism is asked again.",
  "Private things are dropped before anything is saved. Mood reasons and suggested questions are built only from what is left.",
  "Under 18, the AI companion never chats and no mood is noted. The app only connects the two people.",
  "A message in your own voice never guesses if a man or a woman is speaking. If the language needs it, the app asks.",
  "Mood comes from words, never tone, and only for adults. When unsure, it says \"not sure\". They are told beforehand, and can refuse.",
  "You can copy only your own voice: tick a box, then read aloud a short text that says you agree, with three new words each time. The copy is made from that recording and no other. Deleting a voice deletes it at Sarvam too.",
  "Whoever got a call can report a copied voice. The copy is deleted at once.",
  "The words of a chat with the AI are kept only for someone who signed in, for 30 days unless they choose otherwise or switch it off. The other person is told first, and can say no and still talk. What they ask to keep private is left out, and so is every line that can't be checked.",
  "Where the chat is switched on, no AI reads what two people with accounts write to each other. A notification says who wrote, never what. Each has their own locked copy, which stays until they delete it."
];

export const LIMITS: string[] = [
  "Calls with a link are in the browser, in 11 languages. Your own screens are in the same 11, and a recap is translated into yours by an AI, which can get things wrong. Fluent speakers have checked the languages, but not every text added since. You send a link and they open it. Keep your page open, because that is where you join.",
  "Their phone rings by itself only with our app (mobile/). It has been tried on one Android phone, isn't in any store, and has never run on an iPhone.",
  "The AI can also answer a real phone number when you can't pick up. For now this is open to invited accounts only. The maker of this app has two such numbers: one is only the maker's, the other is for accounts that the maker has invited. Sarvam records those calls and keeps them for a day. On the second number, anyone whom no such account has saved is turned away.",
  "It hasn't been tested with many real people, real noisy rooms or strong accents.",
  "A family call for up to 12 people, each in their own language, is built but switched off. It has never been tried with real people. A translation is heard about five seconds after someone has finished.",
  "We can't prove that a voice is yours. You read a new text aloud each time and the copy is made only from that, but nothing checks who is speaking.",
  "Someone who is deleted and added again keeps their \"stop calling me\" only if their phone number was saved both times. Without a number, nothing is left to know them by.",
  "An emergency reaches you while the app is open, or as a notification where you switched those on. If neither works, nobody is told. It is not a safety service.",
  "About one recap in seven has a mistake, usually a missed note. When someone keeps one worry private, a harmless one may be held back too.",
  "What someone asks to keep private is forgotten by the AI too.",
  "The kept words of a chat, and texts, are locked with a key for each user, but the service holds that key, so this is not end-to-end encryption. AI models decide which lines are private, and they can miss one.",
  "Nothing checks a text between two accounts, so a call for help in one alerts nobody but the person who reads it.",
  "It can't check anyone's age, or that a parent said yes. It trusts the user."
];

export const CHECKS: [string, string, string][] = [
  [
    "Live call scenarios",
    "20 of 20, one of them on a second try after a request limit",
    "25 December 2026"
  ],
  [
    "Calls with made-up noise, like a fan or a busy room",
    "19 of 19: 14 in Hindi, 5 in Tamil",
    "27 December"
  ],
  [
    "After \"call 112\" the AI leaves, and the user can join",
    "6 of 6 calls in Hindi and 1 of 1 in Tamil",
    "27 December"
  ],
  [
    "Replies read correctly by Prism",
    "149 of 153, with no missed stop request or emergency",
    "25 December"
  ],
  [
    "Clean recaps, Hindi, English and Bengali",
    "48 to 51 of 57, with nothing private let through",
    "25 December"
  ],
  [
    "Clean recaps, the eight newest languages",
    "69 of 72, with nothing private let through. Not used for tuning",
    "27 December"
  ],
  [
    "Numbers and times read aloud",
    "55 of 55, in 11 languages. The AI spoke, and Sarvam wrote it down",
    "27 December"
  ],
  [
    "Questions made from recaps",
    "28 shown, none about an illness, money, a death or a secret",
    "28 December"
  ],
  [
    "\"I will come\" as a man or a woman says it, in 4 languages",
    "79 of 80 right and 1 refused, once the user has chosen",
    "27 December"
  ],
  [
    "Clock times in live translation, in 11 languages",
    "right ones refused: 1 in 500 of 80,000. Wrong ones let through: well under 1 in 1,000",
    "28 December"
  ],
  [
    "Delay before a reply",
    "about 1.5 s",
    "27 December"
  ]
];
