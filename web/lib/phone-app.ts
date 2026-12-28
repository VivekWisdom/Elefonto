/**
 * Talking to the phone app, which shows this website and does what a website can't: it rings, signs
 * in with Google and opens the phone's contacts. In a normal browser nothing here does anything.
 */

export type Picked = { name: string; phone: string };

type ToApp =
  | { type: "ready"; signed_in: boolean; language: string }
  | { type: "sign-in"; language: string }
  | { type: "device"; token: string }
  | { type: "signed-out" }
  | { type: "pick-contacts" }
  /** All of them, for the page to tick from. Only apps from 0.4.1 know it. */
  | { type: "list-contacts" }
  | { type: "version" }
  | { type: "share"; text: string };

type FromApp =
  | { type: "push-token"; platform: "android" | "ios"; token: string }
  | { type: "signed-in"; code: string; verifier: string }
  | { type: "contacts"; people: Picked[] }
  | { type: "contact-list"; allowed: boolean; people: Picked[] }
  | { type: "version"; version: string }
  /** A line on the phone was pressed. From 0.4.2. */
  | { type: "open"; page: string };

type Bridge = { postMessage: (message: string) => void };

const EVENT = "phone-app";

function bridge(): Bridge | undefined {
  return (globalThis as { ReactNativeWebView?: Bridge }).ReactNativeWebView;
}

export function inPhoneApp() {
  return bridge() !== undefined;
}

export function tellApp(message: ToApp) {
  bridge()?.postMessage(JSON.stringify(message));
}

/** What a line on the phone may open. The same list as in `mobile/src/logic/links.ts`. */
const PAGE = /^(\/live#[0-9a-f-]{36}|\/people\/\d{1,12})$/;
/** A call may be going on there, or someone may need help, so a press elsewhere leaves them alone. */
const STAYS = /^\/(ring|talk|call|help)(\/|$)/;

/**
 * Whether the page may go there now. `nobodyWaits`: the page of an emergency is open, but the call was
 * on the phone or is over, so nobody can be joined there. Today still shows that they may need help.
 */
export function mayGo(page: string, pathname: string, nobodyWaits = false) {
  return PAGE.test(page) && (!STAYS.test(pathname) || (nobodyWaits && /^\/help\/?$/.test(pathname)));
}

const text = (value: unknown): value is string => typeof value === "string" && value !== "";

/** The message, if it is one we know and has all its parts. Anything else is ignored. */
export function read(detail: unknown): FromApp | null {
  if (typeof detail !== "object" || detail === null) return null;
  const found = detail as Record<string, unknown>;
  const { type, platform, token, code, verifier, people, version, allowed, page } = found;
  if (type === "push-token" && (platform === "android" || platform === "ios") && text(token)) {
    return { type, platform, token };
  }
  if (type === "signed-in" && text(code) && text(verifier)) return { type, code, verifier };
  if (type === "open" && text(page) && PAGE.test(page)) return { type, page };
  if (type === "version" && text(version) && /^[\d.]{1,20}$/.test(version)) {
    return { type, version };
  }
  if (type === "contacts" && Array.isArray(people)) return { type, people: named(people) };
  if (type === "contact-list" && Array.isArray(people) && typeof allowed === "boolean") {
    return { type, allowed, people: named(people) };
  }
  return null;
}

/** Only names and numbers, and nobody without a name. */
function named(people: unknown[]): Picked[] {
  return (people as (Partial<Picked> | null)[]).flatMap((one) =>
    typeof one === "object" && one !== null && text(one.name)
      ? [{ name: one.name, phone: text(one.phone) ? one.phone : "" }]
      : [],
  );
}

/** Listens until the function it returns is called. */
export function hearApp(heard: (message: FromApp) => void) {
  const listen = (event: Event) => {
    const message = inPhoneApp() ? read((event as CustomEvent).detail) : null;
    if (message) heard(message);
  };
  window.addEventListener(EVENT, listen);
  return () => window.removeEventListener(EVENT, listen);
}

/**
 * Asks which version of the phone app this is. Apps before 0.4.0 don't know the question and stay
 * silent, so `heard` may never be called. Returns what stops waiting.
 */
export function askVersion(heard: (version: string) => void) {
  if (!inPhoneApp()) return () => {};
  const stop = hearApp((message) => message.type === "version" && heard(message.version));
  tellApp({ type: "version" });
  return stop;
}
