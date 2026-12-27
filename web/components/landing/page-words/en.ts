import app from "../../../../app.config.json" with { type: "json" };
import { MORE } from "../words.ts";

/**
 * Every text of the landing page. This file is the shape: each other language has one like it, and
 * `lib/landing-words.test.ts` compares them. The examples of a call are in `examples.ts`. A few
 * texts are the app's own, from `lib/words`: "Try it", "Terms of use" and the parts of a recap.
 *
 * Every promise here is held in code and has a test. When one changes, change it in every language.
 */
export const en = {
  /** The browser tab. */
  title: `${app.name}: ${app.hook}`,
  /** Set very large, twice. The shorter the better. */
  tagline: app.tagline,

  mammi: "Mammi",
  you: "You",
  /** From Monday. Three or four letters: they stand side by side on a phone. */
  days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],

  menu: { label: "Menu", guide: "Guide", language: "Language" },

  /** Asks someone new whether they'd like this language. Shown with the English below it. */
  offer: { question: "See this page in English?", others: "Other languages" },

  top: {
    /** What pressing the elephant does. Only screen readers say it. */
    hello: `Say hello to ${app.name}`,
    what: "Send a call link. An AI says hello, in a copy of your voice if you like, and leaves when you join. Busy? It chats with them and sends you a summary.",
    space: "A private space, kept with a cookie. Deleted after three days unless you sign in.",
  },

  /** A made-up week: a line for each scene in `lib/story-motion.ts`. The last three are the Sunday. */
  week: {
    title: "A week you may know",
    lines: [
      "I’ll call Mammi tonight.",
      "The meeting ran late.",
      "She must be asleep by now.",
      "Tomorrow. Definitely.",
      "Groceries, dishes, one more email.",
      "Where did this week go?",
      "You send Mammi a link.",
      "An AI says hello for you.",
      "“Beta! You called!”",
    ],
    /** Small, under the eighth line and the ninth. */
    rohan: "You’re Rohan.",
    alone: "The AI has left. It’s just you two.",
    /** Two bubbles in the pictures: the AI to Mammi, then Mammi. Short. */
    hello: "I’m Rohan’s AI assistant.",
    news: "The marigolds bloomed!",
  },

  /** The phone line, which only the maker of the app has. It must never invite anyone to ring. */
  line: {
    title: `Can’t pick up? ${app.name} answers your phone.`,
    what: "Decline a call, and it takes a message and sends you a summary. It says that it’s an AI and that the call is recorded.",
    limit: "For now this works on the maker’s phone only. Sarvam keeps the recording for a day.",
    /** A notification on the drawn phone. */
    left: "Mammi left a message",
  },

  how: {
    title: "How it works",

    /** The pretend call. Its sound is only in Hindi and English, so the others say that here. */
    call: "Try a pretend call",
    madeUp: "Made-up people, and a stock AI voice.",
    sent: "You’re Rohan. You sent Mammi a link. She sees:",
    nobody: "With sound. Nobody is really called.",
    hears: "Mammi hears",
    silent: "The sound didn’t play, but these are the words.",
    free: "Mammi is free. Are you?",
    yes: "Yes!",
    notNow: "Not now",
    alone: "It’s just the two of you.",
    leaves: "The AI says this, then leaves.",
    company: `${app.name} keeps Mammi company.`,
    chats: "It chats, as an AI and never as you. Then you get a recap:",
    ifBusy: "And if you’re busy?",
    ifFree: "And if you’re free?",
    again: "Start again",

    /** The translated call. In the other languages Mammi speaks that language. */
    speaks: ["Mammi speaks Hindi.", "You speak English."],
    translates: "An example. The AI stays and translates.",
    off: "Off until you switch it on for someone. For adults only.",
  },

  film: {
    title: "See it for real",
    /** The film is in English, so the other languages say that here. */
    what: "Practice calls, cut short. Made-up names, AI voices.",
    label: "How it works, a film of 95 seconds",
  },

  more: {
    title: "More reasons to talk",
    ring: "Ring each other, without AI",
    share: "Share the calls",
    letters: "Keep letters from home",
    calendar: "A calendar you talk to",
    month: "Your month in good moments",
    /** In the drawings: two relatives, and a month. */
    kavya: "Kavya",
    papa: "Papa",
    december: "December",
  },

  /** Where it works today. */
  places: {
    title: "They only need a browser",
    browser: ["Any browser", "No account needed."],
    android: ["Android", "An early app, not in the Play Store yet."],
    iPhone: ["iPhone", "Opens in its browser. There’s no iPhone app."],
  },

  /** What someone on a call says, the answer, and a line below. The README has them all. */
  promises: {
    title: "An elephant never forgets a promise",
    what: "Rules in our code, with tests.",
    who: ["Who is this?", "I’m an AI.", "No AI can skip this line."],
    secret: ["Don’t tell him about my knee.", "Then it won’t.", "In doubt, it’s left out."],
    listening: ["Is it still listening?", "No, it has left.", "It stays only to translate."],
    /** Leads to the README, which is in English: the other languages say so. */
    all: "Every promise",
  },

  limits: {
    title: "What it can’t do",
    help: ["I fell. Help!", "Call 112 now.", "It tries to alert you, but can’t send help."],
    recap: ["Is the recap always right?", "No.", "About one in seven has a mistake."],
    language: [
      "Does it speak my language?",
      `Yes, and ${MORE} more.`,
      "Fluent speakers checked them, but not every newer text.",
    ],
    /** To the README too. */
    all: "The full list",
  },

  /** What each of Sarvam's models does. Their names stay as they are. */
  sarvam: {
    title: "Every AI model runs at Sarvam",
    cloning: "Says hello",
    saaras: "Listens",
    prism: "Checks",
    chat: "Chats",
    bulbul: "Speaks",
    translate: "Translates",
    dictate: "Takes dictation",
    documents: "Reads letters",
    agents: "Answers one phone",
    cowork: "Changes plans",
    tokens: "Picks moments",
    ourCode: ["Our own code", "Decides"],
  },

  end: {
    careful: "Please use made-up names, and nothing private.",
    /** Said only in a language that no fluent speaker has read here yet. Empty in English. */
    isNew: "",
  },
};

export type PageWords = typeof en;
