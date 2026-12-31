import type { CallLanguage } from "./call-languages.ts";
import type { Me, Person } from "./people.ts";
import type { Words } from "./words";

/** Calls to ordinary phones: which way there is to one, why there may be none, and what they cost.
 * What rings, and whether it may, is decided by the server alone. */

/** `agent`: Sarvam's agent rings them and puts them through. `line` and `whatsapp`: the AI is in the
 * room, as after a link. As in core/ways.py. */
export type Way = "app" | "whatsapp" | "agent" | "line" | "link";
export type ByPhone = "line" | "whatsapp";

export type Ways = {
  /** The best one that works now. */
  way: Way;
  /** Why no phone can ring. Then `way` is "link". */
  cannot: string | null;
  others: Way[];
  /** Null: nobody counts them. */
  minutes_left: number | null;
  /** The user saved a number of their own, so a call can come to it. */
  own_phone: boolean;
};

export type PhoneState = "waiting" | "ringing" | "asking" | "coming" | "talking" | "ended";
export type PhoneOutcome = "talked" | "message" | "no_answer" | "busy" | "failed" | "no_talk" | "unknown";
/** `unknown`: it came to the user's own phone, so only they can say whether the two talked.
 * `help`: the alert, if they may need help. */
export type Now = { state: PhoneState; outcome: PhoneOutcome | null; help?: string | null };

/** While the page is in sight. Hidden, only so often that the server knows that they are still there. */
export const LOOK_MS = 1_000;
export const LOOK_HIDDEN_MS = 10_000;
/** So long the two have to be together before it counts as a talk. */
export const TOGETHER_MS = 5_000;

export const isByPhone = (way: unknown): way is ByPhone => way === "line" || way === "whatsapp";

type Who = Pick<Person, "id" | "is_practice" | "is_sample" | "is_adult" | "connection" | "has_app">;

/** Whether Call makes a phone ring, as far as this page can know. Whoever has an account is rung in the
 * app, and the phones of children never ring. */
export function ringsPhone(person: Who, me: Me | null | undefined): boolean {
  if (!me?.calls_phones || person.is_practice || person.is_sample) return false;
  return person.is_adult && person.connection !== "on";
}

/** Whether Call makes our app ring on their phone, which the user linked. It comes before their ordinary
 * phone, because it costs nothing and is what the link was for. Only Call can tell if it still rings. */
export function ringsApp(person: Who): boolean {
  return person.has_app && !person.is_practice && !person.is_sample && person.connection !== "on";
}

/** Whether Call makes any phone of theirs ring. Otherwise there is a link to send. */
export const ringsThem = (person: Who, me: Me | null | undefined) =>
  person.connection === "on" || ringsApp(person) || ringsPhone(person, me);

/** The page that Call opens. */
export function callPage(person: Who, me: Me | null | undefined): string {
  return `/${ringsPhone(person, me) && !ringsApp(person) ? "phone" : "ring"}?person=${person.id}`;
}

/** Their ordinary phone, also for someone whose phone has our app. */
export const ordinaryPage = (person: Who) =>
  `/phone?person=${person.id}${ringsApp(person) ? "&phone=1" : ""}`;

/** What has to be settled before their phone can ring, where the page of the call can do it. */
export function missing(reason: string | null): "number" | "yes" | "still yes" | "on their page" | null {
  if (reason === "no_number") return "number";
  if (reason === "no_consent" || reason === "not_told") return "yes";
  if (reason === "not_checked") return "still yes";
  return reason === "may_have_stopped" ? "on their page" : null;
}

/** Why no phone rings, in the user's words. Null for a reason that this page doesn't know. */
export function whyNoPhone(reason: unknown, name: string, words: Words): string | null {
  const t = words.phones.why;
  switch (reason) {
    case "sample":
    case "stopped":
    case "may_have_stopped":
    case "language_off":
    case "no_consent":
      return words.whyNot[reason];
    case "adults_only":
    case "other_language":
    case "other_country":
    case "other_number":
    case "no_number":
    case "not_told":
    case "not_checked":
      return words.aiLine[reason];
    case "rang_enough":
    case "still_ringing":
    case "no_own_number":
    case "no_minutes":
      return t[reason];
    case "rung_already":
      return t.still_ringing;
    case "too_many_calls":
      return words.limits.busy;
    case "silent": // never why, and never when it isn't
      return words.account.silent(name);
    default:
      return null;
  }
}

// --- what this tab remembers of a call that goes on, so that loading the page again doesn't lose it

/** In the room with them, or waiting there. */
export type Together = {
  id: string;
  person_id: number;
  /** Null when the call comes to the user's own phone. */
  url: string | null;
  token: string | null;
  at: number;
};
/** The AI is in the room, and their phone was rung for it. */
export type Dialled = {
  id: string;
  host_key: string;
  person: string;
  person_id: number;
  language: CallLanguage;
  at: number;
};

const TOGETHER = "phone-call";
const DIALLED = "dialled-call";
const LONGEST_MS = 60 * 60_000; // as on the server

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;
const tab = (): Store => sessionStorage;

function read<T extends { id: string; person_id: number; at: number }>(
  key: string,
  personId: number,
  store: () => Store,
): T | null {
  try {
    const found = JSON.parse(store().getItem(key) ?? "null") as T | null;
    if (typeof found?.id !== "string" || found.person_id !== personId) return null;
    return Date.now() - found.at < LONGEST_MS ? found : null;
  } catch {
    return null; // nothing is kept here, or not by us
  }
}

function write(key: string, value: object | null, store: () => Store) {
  try {
    if (value) store().setItem(key, JSON.stringify(value));
    else store().removeItem(key);
  } catch {
    // The browser keeps nothing for this site. Then a page that is loaded again begins anew.
  }
}

/** What to remember of the server's answer to the press. */
export const begun = (person_id: number, { id, url, token }: Pick<Together, "id" | "url" | "token">): Together => ({
  id,
  url,
  token,
  person_id,
  at: Date.now(),
});
/** Whether the two were together long enough for a talk. */
export const haveTalked = (since: number | null) => since !== null && Date.now() - since >= TOGETHER_MS;

export const keptTogether = (personId: number, store = tab) => read<Together>(TOGETHER, personId, store);
export const keepTogether = (call: Together | null, store = tab) => write(TOGETHER, call, store);
export const keptDialled = (personId: number, store = tab) => read<Dialled>(DIALLED, personId, store);
export const keepDialled = (call: Dialled | null, store = tab) => write(DIALLED, call, store);

// --- money

export type Plan = { key: string; minutes: number; price_paise: number; days: number };
export type MoneyLine = {
  at: string;
  kind: "bought" | "used" | "free" | "given_back";
  minutes: number;
  paise: number | null;
  /** Null when that person was deleted, or it wasn't about anyone. */
  name: string | null;
};
export type PhoneMoney = {
  on: boolean;
  minutes_left: number;
  plan: { key: string; until: string } | null;
  plans: Plan[];
  can_pay: boolean;
  /** Newest first. */
  lines: MoneyLine[];
};

/** Rupees from whole paise. The two are taken apart as whole numbers, so nothing is ever rounded. */
export function rupees(paise: number, locale: string): string {
  const all = Math.abs(Math.round(paise));
  const rest = all % 100;
  const whole = ((all - rest) / 100).toLocaleString(locale);
  return `${paise < 0 ? "−" : ""}₹${whole}${rest ? `.${String(rest).padStart(2, "0")}` : ""}`;
}

/** Minutes for reading: whole, or with one digit after the point. */
export function count(minutes: number, locale: string): string {
  return minutes.toLocaleString(locale, { maximumFractionDigits: 1 });
}

const BOUGHT = "phone-money-before";
const NEW_FOR_MS = 30 * 60_000;

const newest = (lines: MoneyLine[]) => lines.find((line) => line.kind === "bought")?.at ?? "";

/** Before they go to pay: what was the last thing they had bought. */
export function noteBefore(lines: MoneyLine[], store = tab) {
  try {
    store().setItem(BOUGHT, newest(lines));
  } catch {
    // Then the time alone says whether it has arrived.
  }
}

/** Back from paying: whether that money has arrived. */
export function hasArrived(lines: MoneyLine[], now = Date.now(), store = tab): boolean {
  const last = newest(lines);
  if (!last) return false;
  let before: string | null = null;
  try {
    before = store().getItem(BOUGHT);
  } catch {
    // as above
  }
  return before === null ? now - new Date(last).getTime() < NEW_FOR_MS : last !== before;
}

/** Once they sign out or delete everything. */
export function forgetPhoneCalls(store = tab) {
  for (const key of [TOGETHER, DIALLED, BOUGHT]) {
    try {
      store().removeItem(key);
    } catch {
      return;
    }
  }
}

/** Only a secure page of someone else's is ever opened to pay. */
export function payPage(url: string): string | null {
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

/** "4:07" since the two are together. */
export function lasted(ms: number): string {
  const all = Math.max(0, Math.floor(ms / 1000));
  const [minutes, seconds] = [Math.floor(all / 60), all % 60];
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}
