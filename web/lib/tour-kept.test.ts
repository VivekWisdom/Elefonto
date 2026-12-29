import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** What happens when the user is quicker than a page, or comes back to one that Next kept. */

const asked: string[] = [];
const [local, visit] = [new Map<string, string>(), new Map<string, string>()];
const storage = (kept: Map<string, string>) => ({
  getItem: (key: string) => kept.get(key) ?? null,
  setItem: (key: string, value: string) => void kept.set(key, value),
  removeItem: (key: string) => void kept.delete(key),
});
const at = (pathname: string) => {
  const window = { location: { pathname, search: "" }, PushManager: class {}, Notification: class {} };
  Object.assign(globalThis, { window });
};

let appears = () => {};
class Sizes {
  readonly say: () => void;
  constructor(say: () => void) {
    this.say = say;
  }
  observe() {
    appears = this.say;
  }
  disconnect() {
    appears = () => {};
  }
}

beforeEach(() => {
  asked.length = 0;
  local.clear();
  visit.clear();
  at("/");
  Object.assign(globalThis, {
    localStorage: storage(local),
    sessionStorage: storage(visit),
    ResizeObserver: Sizes,
    fetch: async (path: string, { method = "GET" }: RequestInit = {}) => {
      asked.push(`${method} ${path}`);
      return Response.json({ on: true });
    },
  });
});

const offer = async () => {
  const { TourOffer } = await import("../components/tour-offer.tsx");
  return screen(TourOffer, {}, en);
};

test("what was pressed before the tour is still saved when it is sent only after it opened", async () => {
  const { startHere } = await import("./notify.ts");
  let answer: (said: string) => void = () => {};
  const made = { endpoint: "https://push.example", toJSON: () => ({ keys: {} }), unsubscribe: async () => true };
  const pushManager = { getSubscription: async () => null, subscribe: async () => made };
  const serviceWorker = { register: async () => null, ready: Promise.resolve({ pushManager }) };
  Object.defineProperty(navigator, "serviceWorker", { value: serviceWorker, configurable: true });
  const requestPermission = () => new Promise<string>((done) => (answer = done));
  Object.assign(globalThis, { Notification: { requestPermission } });

  at("/settings");
  const on = startHere("AAAA");
  at("/tour"); // they pressed "A tour of the app" while the browser still asked
  answer("granted");
  assert.equal(await on, "on");
  assert.deepEqual(asked, ["PUT /api/notify"]);
});

test("Today doesn't offer the tour again on a page that Next kept, once it was taken", async () => {
  const { answered, offersTour } = await import("./tour.ts");
  const today = await offer();
  await today.sized(120);
  appears();
  assert.match(today.text(), new RegExp(en.tour.yes));
  answered(); // they took it from Settings
  await today.again();
  appears();
  await today.sized(120);
  assert.equal(today.text(), "");
  assert.equal(offersTour(), false);
});

test("a ring that hides the offer for the whole visit doesn't use it up", async () => {
  const { offersTour } = await import("./tour.ts");
  await offer();
  appears(); // the style sheet hides it, so it has no height
  assert.equal(local.size, 0);
  visit.clear(); // the next visit
  assert.equal(offersTour(), true);
  const today = await offer();
  await today.sized(120);
  appears();
  visit.clear();
  assert.equal(offersTour(), false);
});

test("after Not now the keyboard goes on from the same place, and only that once", async () => {
  const today = await offer();
  await today.press(en.ring.notNowButton);
  assert.equal(today.focused(), "span");
  assert.equal(today.text(), "");
  const later = await offer();
  assert.equal(later.text(), "");
  assert.equal(later.focused(), "");
});

test("a second press on Skip, or Esc twice, goes back one page only", async () => {
  const { useLeave } = await import("../app/tour/leave.ts");
  const { startedFrom } = await import("./tour.ts");
  const Skip = () => ({ type: "button", props: { onClick: useLeave("/"), children: "Skip" } });
  startedFrom("settings");
  const tour = await screen(Skip, {}, en);
  await tour.press("Skip");
  await tour.press("Skip");
  assert.deepEqual(tour.went, ["back"]);
  await tour.again(); // forward in the browser: the page was kept, and can be left again
  await tour.press("Skip");
  assert.equal(tour.went.length, 2);
});

test("whoever signs in or opens a space is asked again, whatever this browser remembers", async () => {
  const { answered, askAgain, offersTour, rememberStop, stoppedAt } = await import("./tour.ts");
  answered();
  rememberStop("call");
  assert.equal(offersTour(), false);
  askAgain();
  assert.equal(offersTour(), true);
  assert.equal(stoppedAt(), null);
  for (const [path, times] of [["../app/judges/judges-screen.tsx", 1], ["../components/try-it.tsx", 2], ["../components/keep-space.tsx", 1]] as const) {
    assert.equal(readFileSync(new URL(path, import.meta.url), "utf8").split("askAgain();").length - 1, times, path);
  }
});

test("he hops only for those who want motion, and never beside someone who may need help", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const moving = css.slice(css.indexOf("@media (prefers-reduced-motion: no-preference) {\n  .he-asks"));
  assert.match(moving, /body:has\(\.he-asks\):not\(:has\(\[data-urgent\]\)\) \[data-tour="elephant"\] \{\s+animation: he-hops/);
  assert.equal(css.split("animation: he-hops").length, 2);
});
