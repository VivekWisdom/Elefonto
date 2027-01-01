import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { mayBeTalking, REFUSED, staysOpen } from "./deactivated.ts";
import { replace, screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** What somebody sees whose account the owner of the app deactivated. */

const t = en.deactivated;
const CLOSED = "the closed page";
replace("next/dynamic", `export default () => () => ${JSON.stringify(CLOSED)};`);
const { ApiError, explain, limitReached, ownApi } = await import("./api.ts"); // with the hooks of `screen`
const { UnlessDeactivated } = await import("../components/deactivated.tsx");

const browser = Object.assign(new EventTarget(), { location: { pathname: "/", search: "" } });
Object.assign(globalThis, {
  window: browser,
  document: Object.assign(new EventTarget(), { visibilityState: "visible" }),
});

const APP = "everything else";
const gate = (me: unknown, path = "/", search = "") => {
  browser.location.search = search;
  return screen(UnlessDeactivated, { children: APP }, en, me, path);
};
const off = { deactivated: true };

test("one page stands in the place of every other, also of one that is made later", async () => {
  const pages = ["/", "/calendar", "/people", "/people/7", "/people/family", "/settings", "/voice", "/guard", "/live"];
  for (const path of [...pages, "/ring", "/phone", "/setup", "/connect", "/tour", "/try", "/guide", "/something/new"]) {
    const shown = await gate(off, path);
    assert.equal(shown.text(), CLOSED, path);
    shown.leave();
  }
});

test("nobody else notices anything, and neither does someone we don't know yet", async () => {
  for (const me of [null, { deactivated: false }, {}]) {
    const shown = await gate(me);
    assert.equal(shown.text(), APP);
    shown.leave();
  }
});

test("a call for help opens, and a talk that goes on isn't cut by a reload", async () => {
  for (const [path, search, opens] of [
    ["/help", "", true],
    ["/long-call", "", true],
    ["/join", "", true],
    ["/talk", "", true], // the call is after the #
    ["/talk", "?person=7", false], // a new one
    ["/judges", "", true], // another name can sign in there
  ] as const) {
    assert.equal(staysOpen(path, search), opens, path + search);
    const shown = await gate(off, path, search);
    assert.equal(shown.text(), opens ? APP : CLOSED, path + search);
    shown.leave();
  }
});

test("it closes as soon as something is refused, but never in a talk, and opens again by itself", async () => {
  const asked = () => (globalThis as unknown as { testHooks: { askedAgain?: number } }).testHooks.askedAgain ?? 0;
  const open = await gate({ deactivated: false }, "/people/7");
  browser.dispatchEvent(new Event(REFUSED));
  assert.equal(asked(), 1);
  open.leave();
  browser.dispatchEvent(new Event(REFUSED));
  assert.equal(asked(), 1, "only while it is there");

  for (const path of ["/ring", "/talk", "/phone", "/join", "/help"]) {
    assert.ok(mayBeTalking(path), path);
    const talking = await gate({ deactivated: false }, path);
    browser.dispatchEvent(new Event(REFUSED));
    assert.equal(asked(), 0, path);
    talking.leave();
  }

  const closed = await gate(off);
  browser.dispatchEvent(new Event("focus")); // they come back to it
  assert.equal(asked(), 1);
  closed.leave();
});

test("the server's refusal is noticed wherever it comes, and no other one is", async () => {
  let refused = 0;
  const count = () => (refused += 1);
  browser.addEventListener(REFUSED, count);
  const answer = (status: number, detail: string) => {
    globalThis.fetch = (async () => Response.json({ detail }, { status })) as typeof fetch;
  };
  answer(403, "deactivated");
  await assert.rejects(ownApi("/api/calls", { method: "POST" }));
  assert.equal(refused, 1);
  for (const [status, detail] of [[403, "sign_in_first"], [409, "over"]] as const) {
    answer(status, detail);
    await assert.rejects(ownApi("/api/calls", { method: "POST" }));
  }
  assert.equal(refused, 1);
  browser.removeEventListener(REFUSED, count);
  const error = new ApiError(403, "deactivated");
  assert.equal(limitReached(error, en), t.title);
  assert.equal(explain(error, "Something else", en), t.title);
  assert.equal(limitReached(new ApiError(403, "sign_in_first"), en), null);
});

const me = {
  ...off,
  signed_in: true,
  name: "Tara",
  name_is_made_up: false,
  email: "tara@example.test",
  has_line: true,
  can_watch_calls: true,
};
const person = { id: 7, name: "Nani", is_practice: false };
const page = async (answers: Record<string, unknown> = {}, who: object = me) => {
  globalThis.fetch = (async (path: string) => Response.json(answers[path] ?? (path === "/api/me" ? who : path === "/api/today" ? { suggestion: null } : []))) as typeof fetch;
  const { DeactivatedPage } = await import("../components/deactivated-page.tsx");
  const shown = await screen(DeactivatedPage, {}, en, who);
  shown.leave();
  return shown;
};

test("the page says why, and has what is left: writing to us, signing out and deleting", async () => {
  const shown = await page({
    "/api/feedback/replies": [
      { id: 1, wrote: "Why?", language: "en", reply: "We look into it.", replied_at: "2027-01-01T08:00:00Z", was_read: false },
    ],
  });
  for (const part of [...Object.values(t), "We look into it.", en.about.send, en.keep.signOut, en.voice.forgetMeConfirm]) {
    assert.ok(shown.text().includes(part), part);
  }
  assert.equal(shown.all("main").length, 1);
  assert.deepEqual(shown.all("details").map((one) => one.props.open), [true], "writing to us is open");
  // Nothing leads into the app, which is closed.
  assert.deepEqual(shown.all("a").map((one) => one.props.href), ["/privacy", "/terms"]);
});

test("a space without an account isn't offered to be kept", async () => {
  const shown = await page({}, { ...me, signed_in: false, is_visitor: true, email: null });
  assert.ok(shown.text().includes(en.keep.close) && !shown.text().includes(en.keep.title));
  assert.ok(!shown.all("a").some((one) => String(one.props.href).includes("sign-in")));
});

test("someone who may need help stands above it, without a way to call from here", async () => {
  const shown = await page({
    "/api/today": { suggestion: { person, reason: "emergency" } },
    "/api/live": [
      { id: "l1", name: "Mammi", help: "h1" },
      { id: "l2", name: "Papa", help: null },
    ],
    "/api/long-calls/told": [{ id: "c1", name: "Dada" }],
    "/api/line/calls": [
      { id: "o1", created_at: "2027-01-01T08:00:00Z", phone_ending: "12", urgent: true, state: "none", notes: [], person_id: 9, name: "Chacha", may_have_stopped: false, connected: true },
      { id: "o2", created_at: "2027-01-01T08:00:00Z", phone_ending: "34", urgent: false, state: "ready", notes: ["Hello"], person_id: 10, name: "Mausi", may_have_stopped: false, connected: true },
    ],
  });
  const text = shown.text();
  for (const name of ["Nani", "Mammi"]) assert.ok(text.includes(en.today.mayNeedHelp(name)), name);
  assert.ok(text.includes(en.today.emergency) && text.includes("Chacha"));
  assert.ok(!text.includes("Papa") && !text.includes("Mausi"), "only what may be danger");
  assert.ok(text.indexOf("Nani") < text.indexOf(t.title));
  assert.deepEqual(shown.all("a").map((one) => one.props.href), ["/help#h1", "/long-call#c1", "/privacy", "/terms"]);
});

test("every page for somebody with a space is inside `Screens`, which has the gate", () => {
  const read = (file: string) => readFileSync(file, "utf8");
  assert.match(read("components/screens.tsx"), /<UnlessDeactivated>\{children\}<\/UnlessDeactivated>/);
  const without = readdirSync("app", { recursive: true, encoding: "utf8" })
    .filter((file) => file.endsWith("page.tsx") && !file.startsWith("(app)") && !read(`app/${file}`).includes("<Screens>"))
    .map((file) => file.replace("/page.tsx", ""));
  // What somebody's link opens, and what everybody may read.
  assert.deepEqual(without.sort(), ["app", "call", "family", "how-it-works", "message", "open", "privacy", "terms", "welcome"]);
  // The menu isn't on the page of a long call either.
  assert.match(read("components/nav.tsx"), /if \(useMe\(\)\?\.deactivated\) return null;/);
  assert.match(read("app/(app)/long-call/long-call-screen.tsx"), /\{deactivated \? \(\s*<Back to="\/">/);
});
