import { isLanguage, type Language } from "../languages.ts";

/**
 * What this browser remembers of a family call, so that a page that was closed or loaded again can go
 * on with it. The keys are secrets: they never leave it but to our API.
 */

/** For whoever is in a call, only in this tab. */
export type Seat = {
  code: string;
  /** Brings them back to their own place, without taking a second one. */
  seat: string;
  name: string;
  language: Language;
};

/** For whoever made the link, until it ends: they send it in another app and come back. */
export type Hosting = {
  id: string;
  code: string;
  host_key: string;
  ends_at: string;
  /** Missing for a call that this browser didn't make the link for. */
  language?: Language;
  /** Of the circle that the call is for. Its page finds it again on every device. */
  circle_id?: number;
};

const SEAT = "family-seat";
const HOST = "family-host";
/** The calls of circles by their ID, beside the one without a circle: there may be several. */
const CIRCLES = "family-host-circles";

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const text = (value: unknown): value is string => typeof value === "string" && value !== "";

function read(store: () => Store, key: string): Record<string, unknown> | null {
  try {
    const found: unknown = JSON.parse(store().getItem(key) ?? "null");
    return typeof found === "object" ? (found as Record<string, unknown> | null) : null;
  } catch {
    return null; // nothing is kept here, or not by us
  }
}

function write(store: () => Store, key: string, value: object | null) {
  try {
    if (value) store().setItem(key, JSON.stringify(value));
    else store().removeItem(key);
  } catch {
    // The browser keeps nothing for this site. Then a page that is closed begins from the start.
  }
}

const tab = () => sessionStorage;
const browser = () => localStorage;

export function keptSeat(code: string, store = tab as () => Store): Seat | null {
  const found = read(store, SEAT);
  if (!found || found.code !== code || !text(found.seat) || !text(found.name)) return null;
  if (!isLanguage(found.language)) return null;
  return { code, seat: found.seat, name: found.name, language: found.language };
}

export const keepSeat = (seat: Seat | null, store = tab as () => Store) => write(store, SEAT, seat);

function readHost(found: unknown): Hosting | null {
  if (typeof found !== "object" || !found) return null;
  const { id, code, host_key, ends_at, language, circle_id } = found as Record<string, unknown>;
  if (!text(id) || !text(code) || !text(host_key) || !text(ends_at)) return null;
  if (language !== undefined && !isLanguage(language)) return null;
  return {
    id,
    code,
    host_key,
    ends_at,
    ...(language ? { language } : {}),
    ...(typeof circle_id === "number" ? { circle_id } : {}),
  };
}

const isOpen = (call: Hosting | null, now: Date): call is Hosting =>
  call !== null && new Date(call.ends_at) > now;

/** The call without a circle that this browser made the link for, while it is open. */
export function hosting(now = new Date(), store = browser as () => Store): Hosting | null {
  const found = readHost(read(store, HOST));
  if (isOpen(found, now)) return found;
  if (found) write(store, HOST, null);
  return null;
}

const ofCircles = (now: Date, store: () => Store) =>
  Object.values(read(store, CIRCLES) ?? {}).map(readHost).filter((one) => isOpen(one, now));

/** The call with this link, if it is this browser's. Without a code the newest one: an alert opens the
 * page of the call without it, because we don't have it. */
export function hostOf(code: string, now = new Date(), store = browser as () => Store): Hosting | null {
  const own = hosting(now, store);
  const all = own ? [own, ...ofCircles(now, store)] : ofCircles(now, store);
  if (code) return all.find((one) => one.code === code) ?? null;
  return all.sort((a, b) => Date.parse(b.ends_at) - Date.parse(a.ends_at))[0] ?? null;
}

export function keepHosting(host: Hosting, store = browser as () => Store) {
  if (host.circle_id === undefined) return write(store, HOST, host);
  const others = ofCircles(new Date(0), store).filter((one) => one.id !== host.id && one.circle_id !== host.circle_id);
  write(store, CIRCLES, Object.fromEntries([...others, host].map((one) => [one.id, one])));
}

/** Once it is over. */
export function dropHosting(id: string, store = browser as () => Store) {
  if (readHost(read(store, HOST))?.id === id) write(store, HOST, null);
  const others = ofCircles(new Date(0), store).filter((one) => one.id !== id);
  write(store, CIRCLES, others.length ? Object.fromEntries(others.map((one) => [one.id, one])) : null);
}

/** The circle was deleted, and its call goes on. Then it is found where a call without a circle is. */
export function circleIsGone(circle_id: number, now = new Date(), store = browser as () => Store) {
  const call = ofCircles(now, store).find((one) => one.circle_id === circle_id);
  if (!call) return;
  dropHosting(call.id, store);
  if (!hosting(now, store)) keepHosting({ ...call, circle_id: undefined }, store);
}

/** Once they sign out or delete everything. */
export function forgetFamilyCalls() {
  keepSeat(null);
  write(browser, HOST, null);
  write(browser, CIRCLES, null);
}

/** The code sits after the # so that it never reaches a server log. */
export const familyLink = (code: string, site: string) => new URL(`/family#${code}`, site).href;
