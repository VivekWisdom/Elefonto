import { type CallLanguage, yourNameIn } from "./call-languages";
import type { Language } from "./languages";
import type { Slot, Times } from "./times";
import type { Words } from "./words";

export type Style = "warm" | "neutral" | "happy" | "expressive" | "sad";
export type Refusal = "sample" | "stopped" | "may_have_stopped" | "language_off" | "no_consent";

/** The same as in core/age.py. A test compares the two. */
export const AGE_GROUPS = ["under_13", "13_17", "18_39", "40_59", "60_74", "75_plus"] as const;
export type AgeGroup = (typeof AGE_GROUPS)[number];
/** The AI never chats with them, and their mood is never noted. */
export const MINORS: AgeGroup[] = ["under_13", "13_17"];
/** Speaking slower and waiting longer start switched on for them. */
export const STARTS_SLOW: AgeGroup[] = ["75_plus"];

export type Person = {
  id: number;
  name: string;
  relation: string;
  timezone: string;
  /** Of their calls. The user's screens have their own. */
  language: CallLanguage;
  is_adult: boolean;
  /** null for someone added before there were groups. */
  age_group: AgeGroup | null;
  speak_slower: boolean;
  wait_longer: boolean;
  is_practice: boolean;
  /** Made up for a judge's space. Nobody can call, write to or invite them. */
  is_sample: boolean;
  every_days: number;
  availability: Times;
  /** null when the user hasn't said, or for the practice person. */
  suits_now: boolean | null;
  good_today: Slot[] | null;
  next_good: Slot | null;
  opening_style: Style;
  mood_enabled: boolean;
  /** Whether the AI stays on their calls to translate, when the two use different languages. */
  translate_calls: boolean;
  /** The last four digits of the number they ring from, if the user saved it. */
  phone_ending: string | null;
  mood_refused: boolean;
  consent_at: string | null;
  stopped: boolean;
  /** Whether they have an account and are connected with the user. Never who ended it. */
  connection: "none" | "on" | "ended";
  /** An invitation to connect is still open. */
  invited: boolean;
  /** They have no account, but their phone rings in our app: it was paired with a link of the user's. */
  has_app: boolean;
  /** Added only to be invited: nobody has said who they are, how old, or where. */
  details_missing: boolean;
  /** Heard after a phone call. Our calls are paused until the user has asked them. */
  may_have_stopped: boolean;
  days_since: number | null;
  cannot_ring: Refusal | null;
};

export const STEPS = [
  "how",
  "kept",
  "name",
  "sound",
  "hours",
  "voice",
  "people",
  "ready",
] as const;
export type Step = (typeof STEPS)[number];

export type SpeaksAs = "man" | "woman" | null;

export type Me = {
  /** `practice` is in older spaces only: they were to try a call after all the rest. */
  setup_step: Step | "practice" | "done";
  /** Their space ends by itself, unless they sign in. */
  is_visitor: boolean;
  /** Opened with the judges' password, and filled with made-up people. */
  is_judge: boolean;
  signed_in: boolean;
  /** They have said that they are 18 or over, so they aren't asked again. */
  said_adult: boolean;
  name: string;
  /** They still have the name we gave them, so it isn't theirs. */
  name_is_made_up: boolean;
  /** Of their Google account. Null until they sign in. */
  email: string | null;
  /** In messages in their voice. Null: they haven't said, and nothing is guessed. */
  speaks_as: SpeaksAs;
  /** Someone who got a call said the voice was copied without permission. */
  voice_reported: "no" | "deleted" | "blocked";
  styles: Opening[];
  /** Of the screens. */
  language: Language;
  /** The ones a person can be called in. */
  call_languages: CallLanguage[];
  can_translate: boolean;
  /** People can ring them on a number that the AI answers. */
  has_line: boolean;
  /** Whether the phone app is ready, so that people can be invited to it. */
  can_ring_phones: boolean;
  /** Only the owner: they have the admin page. */
  sees_numbers: boolean;
  /** Messages in the user's own voice are switched on. */
  can_send_messages: boolean;
  /** The words of chats can be written down for them, once they switch it on. */
  can_keep_words: boolean;
  /** An AI actor can play the practice person in a live call. The recorded one is always there. */
  mammi_can_answer: boolean;
  /** The elephant on Today can be told what to do. */
  can_tell: boolean;
  /** And he answers aloud. */
  tell_speaks: boolean;
  /** And he can stay open over every page, listening for the next thing. */
  tell_stays: boolean;
  /** And a sentence may be about the one before, or ask for two things. */
  tell_talks: boolean;
  /** And he holds a live talk: he can be interrupted, and corrected in the middle. */
  tell_live: boolean;
  /** One chat for each person, on their page. */
  can_chat: boolean;
  /** A text that another account wrote to them. */
  can_report?: boolean;
  /** Their phone can tell their family that they are on a long call with someone they haven't saved. */
  can_watch_calls?: boolean;
  /** The AI may ring ordinary phones for them, so whoever is asked for a yes has to know of it. */
  rings_phones: boolean;
  /** One link brings up to 12 people into a call, each in their own language. */
  can_family_call: boolean;
  /** Strangers can be answered for them by the guard, which they can try. */
  can_guard?: boolean;
  /** And they are told of its calls, also of those on the phones of others. */
  sees_guard?: boolean;
  /** And it can do so by itself, at a time they set. */
  times_calls: boolean;
  /** Press Call, their ordinary phone rings, and the two talk. */
  calls_phones?: boolean;
  /** The AI remembers people for longer than a few chats, once they said yes to that. */
  lasts_memory?: boolean;
  /** Their space is deleted if nobody opens it for three months. Never so for the owner, say. */
  ends_unused?: boolean;
  /** There an AI connects the two, which the message that asks for their yes has to say. */
  connects_calls?: boolean;
  /** The AI can ask someone at a set time whether they are free, and then bring the user in. */
  brings_in?: boolean;
  /** They get a notice when somebody is free on a call by link, unless its page says that it is in front. */
  tells_free?: boolean;
  /** Their people can give one ring to a number, and the user is told who it was. */
  takes_missed_calls?: boolean;
  /** Calls to phones use up the minutes of a plan. */
  phone_money?: boolean;
  /** Switched off for now by the owner: nothing new, but what is there stays. */
  paused?: ("own_voice" | "chat" | "words" | "shared_line" | "lasting_memory")[];
  /** By the owner of the app: they can read and delete, and reach nobody. */
  deactivated?: boolean;
  /** For this browser's notifications. Null: there are none. */
  notify_key: string | null;
};

/** Whether two connected accounts can write to each other here now. */
export function canWrite(me: Me | null | undefined) {
  return Boolean(me?.can_chat && !me.paused?.includes("chat"));
}

/** Whether anything new is remembered for longer. What is there can be read and deleted also without. */
export function remembersMore(me: Me | null): boolean {
  return Boolean(me?.lasts_memory && !me.paused?.includes("lasting_memory"));
}

/** What the app says about two accounts. It speaks of writing only where they can. */
export function accountWords(words: Words, texts: boolean): Words["account"] {
  return texts ? { ...words.account, ...words.texts.account } : words.account;
}

type Opening = {
  style: Style;
  recorded: boolean;
  /** In Hindi. */
  says: string;
  says_in: Partial<Record<CallLanguage, string>>;
};

/** What a new person's calls start in. Most families talk in the language someone reads in. */
export function likelyCallLanguage(me?: Me): CallLanguage {
  const reads = me?.language ?? "en";
  return reads !== "en" && me?.call_languages.includes(reads) ? reads : "hi";
}

/** The words this person hears first in a cloned voice, and the language they are in. */
export function openingFor({ says, says_in }: Opening, me: Me, person?: Person) {
  const lang = person && says_in[person.language] ? person.language : "hi";
  const text = (says_in[lang] ?? says)
    .replaceAll("{person}", person?.name ?? "…")
    .replaceAll("{user}", yourNameIn(lang, me.name));
  return { lang, text };
}

/** Stored in lower case, because sentences use them: "your aunt". */
export const RELATIONS = [
  "wife",
  "husband",
  "partner",
  "daughter",
  "son",
  "mother",
  "father",
  "sister",
  "brother",
  "grandmother",
  "grandfather",
  "granddaughter",
  "grandson",
  "aunt",
  "uncle",
  "niece",
  "nephew",
  "cousin",
  "mother-in-law",
  "father-in-law",
  "sister-in-law",
  "brother-in-law",
  "friend",
];

function capitalise(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "Aunt", or what the user typed themselves. */
export function relationName(relation: string, t: Words) {
  const known: Record<string, string> = t.relations;
  return known[relation] ?? capitalise(relation);
}

/** The same inside a sentence: "your aunt". */
export function relationInside(relation: string, t: Words) {
  return RELATIONS.includes(relation) ? relationName(relation, t).toLowerCase() : relation;
}

/** One line about them. Who they are is left out until someone has said it. */
export function inShort(person: Person, t: Words) {
  const talked = lastTalked(person.days_since, t);
  return person.relation ? t.people.line(relationName(person.relation, t), talked) : talked;
}

export function lastTalked(days: number | null, { people: t }: Words) {
  if (days === null) return t.talkedUnknown;
  return days === 0 ? t.talkedToday : t.talked(days);
}
