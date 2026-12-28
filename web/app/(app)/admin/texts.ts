import { dayAndMonth } from "@/lib/times";
import { en } from "@/lib/words/en";
import { adminLink } from "./link";

/**
 * Everything on the admin page. Only the owner reads it, so it is in English in every language and
 * isn't in `lib/words`. The counts keep the texts they had there, also in English.
 */
export const t = {
  title: adminLink.name,
  about: "Only you see this page.",
  settings: "Settings",
  notReady:
    "Nothing can be changed here yet: the database doesn’t have the tables of this page. Run “supabase db push” first.",
  failed: "That didn’t work. Look at how it is now, and try again.",
  soon: "It counts within a few seconds.",
  keep: "Leave it as it is",

  numbers: "Phone numbers",
  own: "Your number",
  /** When it belongs to another account. */
  first: "The first number",
  shared: "The shared number",
  forNamed: "For everyone you let use the phone line.",
  gone: "This number belongs to nobody. Its account was deleted, so nobody hears of calls to it. Link it to an account.",
  notSetUp: "It isn’t fully set up on the server.",
  missing: (names: string[]) => `Missing or wrong there: ${names.join(", ")}`,
  byServer: "Linked by a setting on the server.",
  unheard: (name: string) =>
    `Alerts reach nobody: ${name} has no browser with notifications and no phone with the app. That is also so when a caller needs help.`,
  alerts: (on: boolean) => `Alerts ${onOff(on)}`,
  join: (on: boolean) => `Join ${onOff(on)}`,
  onlyMine: (on: boolean) => `Only my people ${onOff(on)}`,
  link: "Link to another account",
  email: "The email they sign in with",
  firstSpace: "Link to the first space, which opens with the code",
  look: "Find the account",
  unknown: "Nobody has signed in with that email.",
  again: "That email belongs to another account now. Find it again.",
  linkTo: (name: string, email: string | null) => `Link this number to ${whose(name, email)}?`,
  stays: "People and saved numbers don’t move. They stay in the account they are in.",
  /** The agent says it when our server doesn't answer. */
  defaultName: "Then change the default name at Sarvam to the first name of this account: a caller hears it when our server doesn’t answer in time.",
  noJoin: "Join is off for this account. It rings the phone number that is set at Sarvam, and that one belongs to another account.",
  linkYes: (name: string) => `Link it to ${name}`,
  /** A server may have read the old link, or that there was none, and can't know that it changed. */
  linked: (name: string) =>
    `The number belongs to ${name} now. A server that can’t read this in time still answers for the account before it, for up to a day. Put the app online again: a new deployment makes all servers forget that account.`,

  features: "Features",
  featuresOff: (off: number) => (off ? `Features (${off} switched off)` : "Features"),
  on: "On",
  off: "Off",
  switchOn: "Switch on",
  switchOff: "Switch off",
  askOff: (name: string) => `Switch off “${name}” for everyone?`,
  elsewhere: "To be set up on the server first",

  inAll: "Accounts",
  newWeek: "New this week",
  callsToday: "Calls today",
  activeToday: "Active today",
  active7: "Active in 7 days",
  active28: "Active in 28 days",
  costToday: "Cost today",
  costMonth: "Cost this month",
  openFeedback: "Open feedback",
  faultsToday: "Faults today",

  costs: "Costs",
  notMeasured:
    "Costs aren’t measured yet: the database doesn’t have the tables for them. Run “supabase db push” first.",
  estimate: (read: string) =>
    `Our own estimate in rupees, before GST, with Sarvam’s prices of ${read}. Sarvam’s bill is what counts.`,
  measured: (since: string) => `Measured since ${since}.`,
  nothingUsed: "Nothing was used yet.",
  today: "Today",
  month: "This month",
  lately: "Last 28 days",
  eachDay: "Each day",
  chart: (most: string) => `Cost of each of the last 28 days. The highest is ${most}.`,
  highest: (most: string) => `Highest day: ${most}`,
  inNumbers: "All 28 days in numbers",
  byService: "By service, last 28 days",
  byFeature: "By feature, last 28 days",
  mostCostly: "Accounts that cost most, last 28 days",
  nobodys: "Nobody’s",
  whatIsNobodys:
    "Visitors, deleted accounts, and calls to the shared number that were for nobody on a list.",
  lessThan: "under ₹0.01",
  noPrice: "price not set",
  onlyMinutes: "minutes only",
  minutes: "minutes",
  requests: (count: number) => (count === 1 ? "1 request" : `${count.toLocaleString("en-IN")} requests`),
  units: {
    characters: "characters",
    tokens_in: "tokens in",
    tokens_cached: "tokens cached",
    tokens_out: "tokens out",
    pages: "pages",
    voices: "voices",
    minutes: "minutes",
    pulses: "times 30 seconds",
  },
  /** `Service` in the API. */
  services: {
    listening: "Speech to text",
    dictate: "Dictate",
    speech: "The AI’s voice",
    latest_speech: "Sarvam’s latest TTS model",
    own_voice: "Speaking in a copied voice",
    voice_copy: "Copying a voice",
    translation: "Translation",
    chat: "Sarvam 105B",
    prism: "Prism",
    open_model: "Open model for “This month”",
    pages: "Reading letters",
    phone_agent: "Phone agent",
    telephony: "Phone minutes",
    plan_agent: "Week plan agent",
    livekit: "LiveKit, while the AI is in a call",
    unknown: "Another model",
  },
  /** `Feature` in `core/prices.py`: what it was for. */
  uses: {
    call: "Calls with the AI",
    recap: "Recaps",
    translation: "Recaps in another language",
    voice: "One’s own voice, and hearing the opening",
    elephant: "The elephant’s card",
    dictation: "Reminders and notes said aloud",
    letter: "Letters",
    questions: "Questions from recaps",
    month: "“This month”",
    messages: "Messages",
    week_plan: "Week plans",
    phone_line: "The phone line",
    ring_out: "Ringing ordinary phones",
    other: "Something else",
  },

  dailyLimit: "Daily limit",
  noTable:
    "No limit can be set yet: the database doesn’t have the table for it. Run “supabase db push” first.",
  forEveryone: "Everyone together, rupees a day",
  forEach: "Each account, rupees a day",
  visitorsToo:
    "Visitors have no amount of their own and count only in the one for everyone.",
  noneIfEmpty: "Empty means no limit.",
  usedToday: (cost: string) => `${cost} used today by everyone.`,
  wholeRupees: "Use whole rupees, from 1 to 10,00,000, or leave it empty.",
  save: "Save",
  saved: "Saved. It counts within a few seconds.",
  /** `names`: what has no price today. */
  uncounted: (names: string) =>
    `This is our own estimate${names && `, without ${names}, which have no price here`}. Costs are known only after use, so a limit is always passed by a little.`,
  whatStops:
    "Once it is reached, nothing new that costs money starts until midnight in India: AI calls, copying a voice, dictation, letters, translations.",
  whatGoesOn:
    "Always go on: calls that have begun, 112 and alerts, calls between two accounts, texts, your own number, and your account.",
  askLimit: (most: string, cost: string) => `Set ${most} a day? ${cost} is used today already.`,
  stopsNow: "Then nothing new that costs money starts for anyone but you until midnight in India.",
  setIt: "Set it",
  usedOf: (cost: string, most: string, percent: number) =>
    `${cost} of ${most} used today (${percent}%)`,
  limitReached:
    "Today’s limit is reached. For everyone but you, nothing new that costs money starts until midnight in India.",
  spentToday: "Today’s limit reached",
  /** In the middle of a sentence. */
  unpriced: {
    latest_speech: "Sarvam’s latest TTS model",
    voice_copy: "copying voices",
    plan_agent: "the week plan’s agent",
    livekit: "LiveKit",
  } as Record<string, string>,

  accounts: "Accounts",
  search: "Search by email",
  find: "Search",
  nobody: "No account has that in its email.",
  since: (day: string) => `Since ${day}`,
  admin: "Admin",
  mayUse: "May use the phone line",
  mayNot: "May not use the phone line",
  /** The first number is linked to them, and nobody allowed them more. */
  onlyFirst: "Has the first number, and no more",
  sortBy: "Sort by",
  sorts: { newest: "Newest", active: "Last active", cost: "Cost" },
  lastActive: (day: string) => `Last active ${day}`,
  costs28: (cost: string) => `${cost} in 28 days`,
  before: "Back",
  next: "Next",
  page: (page: number, pages: number) => `Page ${page} of ${pages}`,
  lastDay: "Last active",
  notSeen: "Not since we began to note it",
  callsMonth: "Calls started this month",
  noneReached: "No daily limit reached in the last 24 hours.",
  reached: (names: string[]) => `Daily limit reached in the last 24 hours: ${names.join(", ")}`,
  /** `Kind` in `core/limits.py`. */
  limits: {
    visit: "opening a space",
    call: "calls answered by the AI",
    clone: "copying a voice",
    listen: "hearing an opening",
    translate: "translated recaps",
    dictate: "saying a reminder or note aloud",
    month: "“This month”",
    letter: "reading letters",
    note: "notes about letters",
    invite: "invites",
    direct: "ringing other accounts",
    message: "messages in their own voice",
    heard: "messages heard or answered",
    text: "texts",
    plan: "week plans",
    change: "changes to a week plan",
    line: "calls to the shared number",
    ring_out: "ringing ordinary phones",
    feedback: "feedback",
    tell: "telling the elephant",
    speak: "the elephant’s spoken answers",
    ask: "questions from recaps",
  },
  first50: "Not more than 50 are shown. Search for the others by email.",
  two: "Two accounts have this email, so nobody can tell which one is meant. Taking it back works, and counts for both.",
  give: "Allow it",
  take: "Take it back",
  askGive: (who: string) => `Let ${who} use the phone line? The AI can then ring phones for them.`,
  askTake: (who: string) => `Take the phone line away from ${who}?`,
  noEmail: "This account has no email, so it can’t be changed here.",

  going: en.numbers.title,
  notCounted: "Spaces that were deleted are no longer counted.",
  health: "Health",
  database: "Database",
  fast: (ms: number) => `Answers in ${ms} ms`,
  noAnswer: "No answer",
  cleanUp: "Daily clean-up",
  notNoted: "Not since we began to note it",
  late: "The daily clean-up is late. What we promised to delete may still be there.",
  last7: "Last 7 days",
  onServer: (there: number, all: number) => `Settings on this server (${there} of ${all} set)`,
  onlyNames: "Whether each is set, never what is in it. The worker has its own.",
  settingGroups: {
    needed: "Always needed",
    voices: "Voices",
    phones: "Notifications and phones",
    line: "The phone line",
    ring_out: "Ringing ordinary phones",
    more: "Features",
  },
  yes: "Yes",
  no: "No",
  /** Beside those in `lib/words`. */
  faults: { costs: "Uses of Sarvam whose cost wasn’t noted" },
  wrote: en.access.wrote,
  nobodyWrote: "Nobody has written yet.",
  done: "Done",
  markDone: "Mark as done",
  openAgain: "Open again",
  answer: "Answer",
  answerAgain: "Answer again",
  yourAnswer: "Your answer",
  whereTheyRead: "They read it in the app, in Settings. No email or notification is sent.",
  takesItsPlace: "It takes the place of the answer before.",
  sendAnswer: "Save the answer",
  cancel: "Cancel",
  answerRead: "Your answer, read",
  answerUnread: "Your answer, not read yet",
  changes: "Changes",
  keptFor: "A line stays for one year. Nobody can change it.",
  didntGo: (what: string) => `Didn’t go through: ${what}`,
  noChanges: "Nothing has been changed here yet.",
  deleted: "a deleted account",
};

export type FeatureName =
  | "phone_alerts"
  | "join"
  | "shared_line"
  | "ring_out"
  | "own_voice"
  | "chat"
  | "tell"
  | "words"
  | "questions"
  | "plan_agent";

/** Its name, what stops when it is switched off, and what the server needs to have it at all. */
export const FEATURES: Record<FeatureName, { name: string; stops: string; needs: string }> = {
  phone_alerts: {
    name: "Phone alerts",
    stops: "Nobody is told that someone is on the phone line. A call for help still alerts them.",
    needs: "LINE_ALERTS or SHARED_LINE_ALERTS",
  },
  join: {
    name: "Join a phone call",
    stops: "Nobody can join a call on the phone line, also not one that is going on.",
    needs: "LINE_JOINS",
  },
  shared_line: {
    name: "The shared number",
    stops: "Callers hear that the number can’t take messages now, and to call 112 in danger.",
    needs: "LINE_SHARED or SHARED_LINE_ON",
  },
  ring_out: {
    name: "Ringing ordinary phones",
    stops: "The AI rings no ordinary phone.",
    needs: "RING_OUT and the settings that begin with it",
  },
  own_voice: {
    name: "Messages in one’s own voice",
    stops: "Nobody can make a new one. Links that were sent still work, and answers still come.",
    needs: "OWN_VOICE_MESSAGES",
  },
  chat: {
    name: "Texts in the chat",
    stops: "Nobody can send a new text. What is there stays, and answers still come.",
    needs: "CHAT",
  },
  tell: {
    name: "The elephant’s card on Today",
    stops: "Nobody can tell him what to do. What was saved with it stays.",
    needs: "TELL",
  },
  words: {
    name: "Saving the words of chats",
    stops: "Nothing more is written down. Everyone can still read and delete what they have.",
    needs: "KEEP_WORDS and WORDS_KEY",
  },
  questions: {
    name: "Questions from recaps",
    stops: "The question before a call comes from the fixed list.",
    needs: "OWN_QUESTIONS",
  },
  plan_agent: {
    name: "Changing the week plan with a sentence",
    stops: "Plans are still made, but nobody can change one with a sentence.",
    needs: "PLAN_AGENT_ID",
  },
};

const onOff = (on: boolean) => (on ? "on" : "off");

export const whose = (name: string, email: string | null) => (email ? `${name} (${email})` : name);

/** One line of the log. For accounts it has their email of today, or null once they are deleted. */
export type Change = {
  at: string;
  by: string | null;
  what: string;
  about: string | null;
  old: string | null;
  new: string | null;
};

export function changed(change: Change): string {
  const { what, about, old, new: now } = change;
  if (what.startsWith("failed:")) {
    return t.didntGo(changed({ ...change, what: what.slice("failed:".length) }));
  }
  const [kind, key] = what.split(":");
  if (kind === "feature") {
    const name = key in FEATURES ? FEATURES[key as FeatureName].name : key;
    return `${name}: ${old} → ${now}`;
  }
  if (kind === "line") {
    const number = key === "first" ? t.first : t.shared;
    return `${number}: ${old ?? t.deleted} → ${now ?? t.deleted}`;
  }
  if (kind === "budget") {
    const amount = (value: string | null) => (/^\d+$/.test(value ?? "") ? `₹${value}` : value);
    const name = key === "everyone" ? t.forEveryone : t.forEach;
    return `${name}: ${amount(old)} → ${amount(now)}`;
  }
  if (kind === "feedback") return `Feedback ${key}: ${now}`;
  if (what === "phone_access") return `Phone line for ${about ?? t.deleted}: ${old} → ${now}`;
  return `${what}: ${old} → ${now}`;
}

export function when(at: string) {
  const moment = new Date(at);
  const time = moment.toLocaleTimeString(en.locale, { hour: "numeric", minute: "2-digit" });
  return `${day(at)}, ${time}`;
}

export const day = (at: string) =>
  `${dayAndMonth(new Date(at), en)} ${new Date(at).getFullYear()}`;

/** Of a day in India, such as "2026-12-28", which is no moment. */
export const dayOf = (date: string) => day(`${date}T12:00:00Z`);
