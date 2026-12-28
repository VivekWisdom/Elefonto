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
  language: Language;
};

const SEAT = "family-seat";
const HOST = "family-host";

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

/** The call this browser made the link for, while it is open. */
export function hosting(now = new Date(), store = browser as () => Store): Hosting | null {
  const found = read(store, HOST);
  if (!found) return null;
  const { id, code, host_key, ends_at, language } = found;
  if (!text(id) || !text(code) || !text(host_key) || !text(ends_at) || !isLanguage(language)) return null;
  if (!(new Date(ends_at) > now)) {
    write(store, HOST, null);
    return null;
  }
  return { id, code, host_key, ends_at, language };
}

export const keepHosting = (host: Hosting | null, store = browser as () => Store) =>
  write(store, HOST, host);

/** Once they sign out or delete everything. */
export function forgetFamilyCalls() {
  keepSeat(null);
  keepHosting(null);
}

/** The code sits after the # so that it never reaches a server log. */
export const familyLink = (code: string, site: string) => new URL(`/family#${code}`, site).href;
