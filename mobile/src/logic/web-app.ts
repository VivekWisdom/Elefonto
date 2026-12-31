import type { Language } from "../../../web/lib/languages.ts";
import type { Platform } from "./api.ts";
import type { CallAt } from "./calls.ts";
import type { ContactList } from "./contacts.ts";
import type { LongCalls } from "./long-calls.ts";
import { type FromPage, fromPage, type Person, pkceScript, type ToPage, toPage } from "./bridge.ts";

/** Someone using the app with the website's screens. `deviceToken` is set once they sign in. */
export type Account = { language: Language | null; deviceToken: string | null };

type Needs = {
  site: string;
  platform: Platform;
  /** Of this app, for the website's Settings. */
  version: string;
  account: { read: () => Promise<Account | null>; write: (account: Account) => Promise<void> };
  /** The sign-in secret, kept in case the phone closes the app while the browser is open. */
  verifier: { read: () => Promise<string | null>; write: (value: string | null) => Promise<void> };
  /** Runs a script in the web view. */
  run: (script: string) => void;
  /** The phone's browser. */
  open: (url: string) => void;
  share: (text: string) => void;
  /** Only the people they choose. */
  pickContacts: () => Promise<Person[]>;
  /** Everyone, for the page to tick from. */
  listContacts: () => Promise<ContactList>;
  /** Asks for what ringing needs, then gives the address for pushes. */
  pushToken: () => Promise<string | null>;
  /** Where a call on the page is heard. */
  callAt: (where: CallAt) => void;
  longCalls: LongCalls;
};

/** The app's side of the bridge, for as long as the web view is there. */
export function webApp(needs: Needs) {
  const { site, account, verifier } = needs;
  let ready = false;
  let signedIn = false;
  /** Set between asking the page for a secret and getting it, so that only that one is taken. */
  let signingIn: Language | null = null;
  /** A code that came back before the page was there to hear it. */
  let waiting: string | null = null;
  /** The page behind a line that was pressed, until the website is there to open it. */
  let toOpen: string | null = null;
  /** The page about long calls is open, so it hears what they allowed once they are back. */
  let asksAboutCalls = false;
  /** On the page itself. A call that rang this phone is none of its business. */
  let inCall = false;

  const say = (message: ToPage) => needs.run(toPage(message, site));

  async function keep(change: Partial<Account>) {
    const before = (await account.read()) ?? { language: null, deviceToken: null };
    await account.write({ ...before, ...change });
  }

  function sayPushToken(token: string | null) {
    if (token && ready && signedIn) say({ type: "push-token", platform: needs.platform, token });
  }

  function callGone() {
    if (inCall) needs.callAt("over");
    inCall = false;
  }

  function openPage() {
    if (!ready || !toOpen) return;
    const page = toOpen;
    toOpen = null;
    if (signedIn) say({ type: "open", page });
  }

  async function sayAboutCalls() {
    say({ type: "long-calls", ...(await needs.longCalls.look().catch(() => ({ there: false }))) });
  }

  async function handOver() {
    if (!ready || !waiting) return;
    const code = waiting;
    waiting = null;
    const secret = await verifier.read();
    if (!secret) return; // never asked for, or used already
    await verifier.write(null);
    say({ type: "signed-in", code, verifier: secret });
  }

  function signIn(language: Language) {
    signingIn = language;
    needs.run(pkceScript(site));
  }

  async function heard(message: FromPage) {
    switch (message.type) {
      case "ready":
        ready = true;
        callGone(); // the page was loaded anew
        signedIn = message.signed_in;
        await keep({ language: message.language });
        await handOver();
        openPage();
        if (signedIn) sayPushToken(await needs.pushToken());
        break;
      case "sign-in":
        signIn(message.language);
        break;
      case "pkce": {
        const language = signingIn;
        signingIn = null;
        if (!language) break;
        await verifier.write(message.verifier);
        needs.open(`${site}/api/sign-in?app=${message.challenge}&language=${language}`);
        break;
      }
      case "device":
        await keep({ deviceToken: message.token });
        break;
      case "signed-out":
        signedIn = false;
        await keep({ deviceToken: null });
        await needs.longCalls.stop().catch(() => null);
        break;
      case "pick-contacts":
        say({ type: "contacts", people: await needs.pickContacts().catch(() => []) });
        break;
      case "list-contacts": {
        const none = { allowed: false, people: [] };
        say({ type: "contact-list", ...(await needs.listContacts().catch(() => none)) });
        break;
      }
      case "call":
        inCall = message.at !== "over";
        needs.callAt(message.at);
        break;
      case "version":
        say({ type: "version", version: needs.version });
        break;
      case "long-calls":
        asksAboutCalls = true;
        if (message.ask === "stop") await needs.longCalls.stop().catch(() => null);
        else if (message.ask !== "look") await needs.longCalls.allow(message.ask).catch(() => null);
        await sayAboutCalls();
        break;
      case "watch-calls":
        asksAboutCalls = true;
        // If this fails, the page hears that it isn't on.
        await needs.longCalls.start(message.key, message.says).catch(() => null);
        await sayAboutCalls();
        break;
      case "share":
        needs.share(message.text);
        break;
    }
  }

  return {
    message: async (data: string, url: string) => {
      const message = fromPage(data, url, site);
      if (message) await heard(message);
    },
    /** The page's own link to sign in was pressed. */
    signIn: async () => signIn((await account.read())?.language ?? "en"),
    /** The browser came back with a code. */
    signedIn: async (code: string) => {
      waiting = code;
      await handOver();
    },
    /** A line on the phone was pressed. */
    openPage: (page: string) => {
      toOpen = page;
      openPage();
    },
    newPushToken: sayPushToken,
    /** The page has gone, and a call on it too. */
    callGone,
    /** They are back in the app, perhaps from Android's settings. */
    isBack: async () => {
      if (ready && asksAboutCalls) await sayAboutCalls();
    },
  };
}
