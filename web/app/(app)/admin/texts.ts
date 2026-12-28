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
  first50: "Not more than 50 are shown. Search for the others by email.",
  two: "Two accounts have this email, so nobody can tell which one is meant. Taking it back works, and counts for both.",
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
  | "plan_agent"
  | "live_mammi"
  | "family_call";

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
  live_mammi: {
    name: "The live made-up Mammi",
    stops: "Nobody can ring her live. The recorded call stays, and so does playing both sides.",
    needs: "PRACTICE_ACTOR, which must not be 0",
  },
  family_call: {
    name: "Family calls",
    stops: "Nobody can start one, and the AI joins none. People with a link can still talk to each other.",
    needs: "FAMILY_CALL and the migration `family_calls`",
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
