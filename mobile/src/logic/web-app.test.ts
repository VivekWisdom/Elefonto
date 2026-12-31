import assert from "node:assert/strict";
import { test } from "node:test";
import { type Account, webApp } from "./web-app.ts";

const SITE = "https://example.com";
const HASH = "a".repeat(43);
const settle = () => new Promise((resolve) => setImmediate(resolve));

function setUp(list = { allowed: true, people: [{ name: "Ravi", phone: "+910000000001" }] }) {
  const scripts: string[] = [];
  const did: string[] = [];
  const allowed = { there: true, on: false, calls: false };
  const kept: { account: Account | null; verifier: string | null } = {
    account: null,
    verifier: null,
  };
  const bridge = webApp({
    site: SITE,
    platform: "android",
    version: "0.4.0",
    account: {
      read: async () => kept.account,
      write: async (next) => void (kept.account = next),
    },
    verifier: {
      read: async () => kept.verifier,
      write: async (next) => void (kept.verifier = next),
    },
    run: (script) => void scripts.push(script),
    open: (url) => void did.push(`open ${url}`),
    share: (text) => void did.push(`share ${text}`),
    pickContacts: async () => [{ name: "Asha", phone: "+910000000000" }],
    listContacts: async () => list,
    pushToken: async () => (did.push("asked to ring"), "push"),
    callAt: (where) => void did.push(`at ${where}`),
    longCalls: {
      look: async () => allowed,
      start: async (key, says) => {
        did.push(`watch ${key} ${says.fine}`);
        allowed.on = true;
      },
      stop: async () => {
        did.push("stop watching");
        allowed.on = false;
      },
      allow: async (what) => void did.push(`allow ${what}`),
    },
  });
  const page = (message: object, url = `${SITE}/`) =>
    bridge.message(JSON.stringify(message), url);
  /** The messages handed to the page so far. */
  const told = () =>
    scripts.flatMap((script) => {
      const detail = script.match(/detail: (\{.*\}) \}\)\); true;$/)?.[1];
      return detail ? [JSON.parse(detail)] : [];
    });
  return { bridge, page, told, scripts, did, kept, allowed };
}

const ready = (signed_in: boolean) => ({ type: "ready", signed_in, language: "ta" });
const pkce = { type: "pkce", verifier: HASH, challenge: "b".repeat(43) };

test("signing in opens the phone's browser and hands the code back once", async () => {
  const { bridge, page, told, scripts, did, kept } = setUp();
  await page(ready(false));
  await page({ type: "sign-in", language: "ta" });
  assert.match(scripts.at(-1)!, /getRandomValues/);
  await page(pkce);
  assert.equal(kept.verifier, HASH);
  assert.deepEqual(did, [`open ${SITE}/api/sign-in?app=${"b".repeat(43)}&language=ta`]);
  await bridge.signedIn("code-1");
  await bridge.signedIn("code-2");
  assert.deepEqual(told(), [{ type: "signed-in", code: "code-1", verifier: HASH }]);
  assert.equal(kept.verifier, null);
});

test("a secret nobody asked for is not taken", async () => {
  const { page, did, kept } = setUp();
  await page(pkce);
  assert.equal(kept.verifier, null);
  await page({ type: "sign-in", language: "ta" });
  await page(pkce);
  await page({ ...pkce, verifier: "c".repeat(43) });
  assert.equal(kept.verifier, HASH);
  assert.equal(did.length, 1);
});

test("a code that comes back before the page is there waits for it", async () => {
  const { bridge, page, told, kept } = setUp();
  kept.verifier = HASH; // the phone closed the app while the browser was open
  await bridge.signedIn("code-1");
  assert.deepEqual(told(), []);
  await page(ready(false));
  assert.deepEqual(told(), [{ type: "signed-in", code: "code-1", verifier: HASH }]);
});

test("only a signed-in page is given the push token, and its device token is kept", async () => {
  const { bridge, page, told, did, kept } = setUp();
  await page(ready(false));
  bridge.newPushToken("early");
  assert.deepEqual([told(), did], [[], []]);
  await page(ready(true));
  assert.deepEqual(told(), [{ type: "push-token", platform: "android", token: "push" }]);
  await page({ type: "device", token: "device-1" });
  assert.deepEqual(kept.account, { language: "ta", deviceToken: "device-1" });
  bridge.newPushToken("changed");
  assert.equal(told().at(-1).token, "changed");
  await page({ type: "signed-out" });
  assert.deepEqual(kept.account, { language: "ta", deviceToken: null });
  bridge.newPushToken("after");
  await settle();
  assert.equal(told().length, 2);
});

test("a pressed line waits for the page, is handed over once, and only to someone signed in", async () => {
  const { bridge, page, told } = setUp();
  const opened = () => told().filter(({ type }) => type === "open");
  bridge.openPage("/people/7"); // the press started the app
  assert.deepEqual(opened(), []);
  await page(ready(true));
  await page(ready(true));
  assert.deepEqual(opened(), [{ type: "open", page: "/people/7" }]);
  bridge.openPage("/people/8");
  assert.equal(opened().length, 2);
  await page({ type: "signed-out" });
  bridge.openPage("/people/9");
  await page(ready(true)); // whoever signs in next doesn't get it
  assert.equal(opened().length, 2);
});

test("the page hears the app's version only when it asks", async () => {
  const { page, told } = setUp();
  await page(ready(false)); // all that an older website says
  assert.deepEqual(told(), []);
  await page({ type: "version" });
  assert.deepEqual(told(), [{ type: "version", version: "0.4.0" }]);
});

test("contacts and sharing", async () => {
  const { page, told, did } = setUp();
  await page({ type: "pick-contacts" });
  assert.deepEqual(told(), [{ type: "contacts", people: [{ name: "Asha", phone: "+910000000000" }] }]);
  await page({ type: "list-contacts" });
  const people = [{ name: "Ravi", phone: "+910000000001" }];
  assert.deepEqual(told().at(-1), { type: "contact-list", allowed: true, people });
  await page({ type: "share", text: "hello" });
  assert.deepEqual(did, ["share hello"]);
});

test("another site can ask for nothing", async () => {
  const { page, told, scripts, did, kept } = setUp();
  for (const message of [ready(true), { type: "pick-contacts" }, { type: "list-contacts" }, { type: "device", token: "x" }]) {
    await page(message, "https://elsewhere.example/");
  }
  assert.deepEqual([told(), scripts, did, kept.account], [[], [], [], null]);
});

const says = {
  title: "Long call",
  alert: "Told: {0}",
  fine: "I’m fine",
  saidFine: "Told them",
  failed: "Again",
  stopped: "Stopped",
};
const KEY = "k".repeat(43);

test("the page switches the watch on, and hears what Android allows when they are back", async () => {
  const { bridge, page, told, did, allowed } = setUp();
  await page(ready(true));
  await bridge.isBack(); // nobody asked yet
  await page({ type: "watch-calls", key: KEY, says });
  assert.ok(did.includes(`watch ${KEY} I’m fine`));
  assert.deepEqual(told().at(-1), { type: "long-calls", there: true, on: true, calls: false });
  await page({ type: "long-calls", ask: "calls" });
  assert.equal(did.at(-1), "allow calls");
  allowed.calls = true;
  await bridge.isBack();
  assert.deepEqual(told().at(-1), { type: "long-calls", there: true, on: true, calls: true });
  await page({ type: "long-calls", ask: "stop" });
  assert.equal(told().at(-1).on, false);
});

test("signing out ends the watch on this phone", async () => {
  const { page, did } = setUp();
  await page(ready(true));
  await page({ type: "signed-out" });
  assert.equal(did.at(-1), "stop watching");
});

test("only our page can switch it on, and only with every word of the notices", async () => {
  const { page, did } = setUp();
  await page({ type: "watch-calls", key: KEY, says }, "https://elsewhere.example/");
  const { stopped: _, ...missing } = says;
  for (const wrong of [
    { key: KEY, says: missing },
    { key: KEY, says: { ...says, more: "x" } },
    { key: KEY, says: { ...says, alert: "x".repeat(301) } },
    { key: "a b", says },
    { key: KEY },
    { says },
  ]) {
    await page({ type: "watch-calls", ...wrong });
  }
  await page({ type: "long-calls", ask: "numbers" });
  assert.deepEqual(did, []);
});

test("a call on the page darkens the screen at the ear, and a page that is loaded again ends that", async () => {
  const { page, did } = setUp();
  for (const at of ["ear", "loud", "over"]) await page({ type: "call", at });
  await page({ type: "call", at: "somewhere" });
  assert.deepEqual(did, ["at ear", "at loud", "at over"]);
  await page({ type: "call", at: "ear" });
  await page(ready(false));
  assert.deepEqual(did.slice(3), ["at ear", "at over"]);
  await page(ready(false));
  assert.equal(did.length, 5, "a call that rang this phone goes on");
});
