import { dayAndMonth } from "@/lib/times";
import { en } from "@/lib/words/en";

/**
 * Everything on the admin page. Only the owner reads it, so it is in English in every language and
 * isn't in `lib/words`. The counts keep the texts they had there, also in English.
 */
export const t = {
  title: "Admin",
  about: "Only you see this page.",
  open: "Phone numbers, features and accounts.",
  settings: "Settings",
  notReady:
    "Nothing can be changed here yet: the database doesn’t have the tables of this page. Run “supabase db push” first.",
  failed: "That didn’t work, and nothing was changed. Try again.",
  soon: "It counts within a few seconds.",
  keep: "Leave it as it is",

  numbers: "Phone numbers",
  own: "Your number",
  shared: "The shared number",
  forNamed: "For everyone you let use the phone line.",
  gone: "This number belongs to nobody. Its account was deleted, so nobody hears of calls to it. Link it to an account.",
  notSetUp: "It isn’t fully set up on the server.",
  missing: (names: string[]) => `Missing or wrong there: ${names.join(", ")}`,
  byServer: "Linked by a setting on the server.",
  alerts: (on: boolean) => `Alerts ${onOff(on)}`,
  join: (on: boolean) => `Join ${onOff(on)}`,
  onlyMine: (on: boolean) => `Only my people ${onOff(on)}`,
  link: "Link to another account",
  email: "The email they sign in with",
  look: "Find the account",
  unknown: "Nobody has signed in with that email.",
  again: "That email belongs to another account now. Find it again.",
  linkTo: (name: string, email: string | null) => `Link your number to ${whose(name, email)}?`,
  stays: "People and saved numbers don’t move. They stay in the account they are in.",
  joinStays: "Join still rings the phone number that is set at Sarvam.",
  linkYes: (name: string) => `Link it to ${name}`,
  linked: (name: string) => `The number belongs to ${name} now.`,

  features: "Features",
  featuresOff: (off: number) => (off ? `Features (${off} switched off)` : "Features"),
  on: "On",
  off: "Off",
  switchOn: "Switch on",
  switchOff: "Switch off",
  askOff: (name: string) => `Switch off “${name}” for everyone?`,
  elsewhere: "To be set up on the server first",

  accounts: "Accounts",
  search: "Search by email",
  find: "Search",
  nobody: "No account has that in its email.",
  since: (day: string) => `Since ${day}`,
  admin: "Admin",
  mayUse: "May use the phone line",
  mayNot: "May not use the phone line",
  give: "Allow it",
  take: "Take it back",
  askGive: (who: string) => `Let ${who} use the phone line? The AI can then ring phones for them.`,
  askTake: (who: string) => `Take the phone line away from ${who}?`,
  noEmail: "This account has no email, so it can’t be changed here.",

  going: en.numbers.title,
  notCounted: "Spaces that were deleted are no longer counted.",
  wrote: en.access.wrote,
  nobodyWrote: "Nobody has written yet.",
  changes: "Changes",
  noChanges: "Nothing has been changed here yet.",
  deleted: "a deleted account",
};

export type FeatureName =
  | "phone_alerts"
  | "join"
  | "only_my_people"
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
  only_my_people: {
    name: "Only my people",
    stops: "Anyone who rings can leave a message again, also where this was chosen.",
    needs: "LINE_CLOSES",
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

export function changed({ what, about, old, new: now }: Change) {
  const [kind, key] = what.split(":");
  if (kind === "feature") {
    const name = key in FEATURES ? FEATURES[key as FeatureName].name : key;
    return `${name}: ${old} → ${now}`;
  }
  if (kind === "line") {
    const number = key === "first" ? t.own : t.shared;
    return `${number}: ${old ?? t.deleted} → ${now ?? t.deleted}`;
  }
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
