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
  | { type: "share"; text: string }
  /** A call on the page: at the ear the screen goes dark. From 0.5.1. */
  | { type: "call"; at: "ear" | "loud" | "over" }
  /** The alert about long calls: what Android allows, its page for one of them, or an end. From 0.5.0. */
  | { type: "long-calls"; ask: "look" | "stop" | "calls" | "whatsapp" | "notices" | "settings" }
  /** `says`: what the phone's own notices say, because they come while the app is closed. */
  | { type: "watch-calls"; key: string; says: Record<string, string> };

/** What Android allows on this phone now. `there`: it can do it at all. */
export type Allowed = { there: boolean } & Partial<
  Record<"on" | "calls" | "whatsapp" | "notices" | "runs", boolean>
>;

type FromApp =
  | { type: "push-token"; platform: "android" | "ios"; token: string }
  | { type: "signed-in"; code: string; verifier: string }
  | { type: "contacts"; people: Picked[] }
  | { type: "contact-list"; allowed: boolean; people: Picked[] }
  | { type: "version"; version: string }
  | ({ type: "long-calls" } & Allowed)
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
const PAGE = /^(\/(live|long-call)#[0-9a-f-]{36}|\/people\/\d{1,12}|\/long-calls)$/;
/** A call may be going on there, or someone may need help, so a press elsewhere leaves them alone. */
const STAYS = /^\/(ring|talk|phone|join|call|help|family)(\/|$)/;

/**
 * Whether the page may go there now. `nobodyWaits`: the page of an emergency is open, but the call was
 * on the phone, so nobody can be joined there. Today still shows that they may need help.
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
  if (type === "long-calls" && typeof found.there === "boolean") {
    const { there, on, calls, whatsapp, notices, runs } = found as Allowed;
    const yes = (value: unknown) => value === true;
    return {
      type,
      there,
      ...{ on: yes(on), calls: yes(calls), whatsapp: yes(whatsapp) },
      ...{ notices: yes(notices), runs: yes(runs) },
    };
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

/**
 * What this phone can do about long calls, each time that it changes. A browser and an older app can't,
 * and say nothing, so after a moment that is the answer. Returns what stops waiting.
 */
export function watchAllowed(heard: (allowed: Allowed) => void, silentFor = 2000) {
  if (!inPhoneApp()) {
    const now = setTimeout(() => heard({ there: false }), 0);
    return () => clearTimeout(now);
  }
  const silence = setTimeout(() => heard({ there: false }), silentFor);
  const stop = hearApp((message) => {
    if (message.type !== "long-calls") return;
    clearTimeout(silence);
    heard(message);
  });
  tellApp({ type: "long-calls", ask: "look" });
  return () => {
    clearTimeout(silence);
    stop();
  };
}
