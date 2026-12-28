import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { type Added, ANDROID_APP, appLink, canInvite, getsApp, makeInvitation, mayBeInvited } from "./invitation.ts";
import type { Me, Person } from "./people.ts";
import { messageToConnect } from "./to-them.ts";

const MOBILE = `9${"0".repeat(9)}`; // made up
const someone = (values: Partial<Person> = {}, phone = MOBILE): Added => ({
  person: {
    id: 7,
    name: "Didi",
    language: "hi",
    timezone: "Asia/Kolkata",
    is_adult: true,
    is_practice: false,
    ...values,
  } as Person,
  phone,
});

test("nobody under 18 is offered an invitation, nor the practice person", () => {
  const people = [
    someone(),
    someone({ id: 8, is_adult: false }),
    someone({ id: 9, is_practice: true }),
  ];
  assert.deepEqual(mayBeInvited(people).map(({ person }) => person.id), [7]);
});

test("the owner's own space is not asked to sign in", () => {
  const me = (signed_in: boolean, is_visitor: boolean) => ({ signed_in, is_visitor }) as Me;
  assert.equal(canInvite(me(true, false)), true);
  assert.equal(canInvite(me(false, true)), true); // can sign in, and keeps this space
  assert.equal(canInvite(me(false, false)), false);
});

test("our server never gets the number, and WhatsApp gets it with the invitation", async () => {
  const sent: unknown[] = [];
  const send = async (path: string, json: object) => {
    sent.push([path, json]);
    return { code: "secret" };
  };
  const sender = { adult: true, timezone: "Asia/Kolkata", texts: false };
  const made = await makeInvitation(someone(), sender, send, "https://example.com/people/new", "en");
  assert.deepEqual(sent, [["/api/people/7/connect", sender]]);
  assert.ok(!JSON.stringify(sent).includes(MOBILE));
  assert.equal(made.link, "https://example.com/connect#secret");
  const chat = new URL(made.chat!);
  assert.equal(chat.pathname, `/91${MOBILE}`);
  assert.equal(chat.searchParams.get("text"), `${made.message}\n${made.link}`);
  // In the language of the user's screens, although their calls are in Hindi.
  assert.equal(made.message, messageToConnect("en", "Didi", ANDROID_APP));
  // Where the two can write to each other too, it says so, and our server learns that it did.
  const both = { ...sender, texts: true };
  const written = await makeInvitation(someone(), both, send, "https://example.com", "en");
  assert.equal(written.message, messageToConnect("en", "Didi", ANDROID_APP, true));
  assert.deepEqual(sent.at(-1), ["/api/people/7/connect", both]);
  // A number whose country isn't sure: the user shares the link in another way.
  const abroad = await makeInvitation(someone({ timezone: "America/New_York" }), sender, send, "https://example.com", "en");
  assert.equal(abroad.chat, null);
});

test("the screen has no other way to a list of people or to our server", () => {
  const screen = readFileSync("components/invite-added.tsx", "utf8");
  assert.equal(screen.match(/\bapi[<(]/g)?.length, 1);
  assert.match(screen, /mayBeInvited\(people\)\.map\(/);
  assert.equal(screen.match(/people\b(?=[.)])/g)?.length, 1);
});

test("an invitation made on someone's page is in the user's own language too", () => {
  const page = readFileSync("app/(app)/people/[id]/connection.tsx", "utf8");
  assert.match(page, /messageToConnect\(words\.language, person\.name, ANDROID_APP, canWrite\(me\)\)/);
});

test("the app is offered on Android only, and never inside the app or before it can be had", () => {
  const get = "https://example.com/app.apk";
  const pixel = "Mozilla/5.0 (Linux; Android 16; Pixel 9a) Chrome/140";
  assert.equal(getsApp(pixel, false, get), get);
  assert.equal(getsApp(pixel, true, get), null);
  assert.equal(getsApp(pixel, false, null), null);
  assert.equal(getsApp("Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)", false, get), null);
  assert.match(appLink("Ab_1-x"), /^[a-z]+:\/\/connect\?invite=Ab_1-x$/); // read by mobile/src/logic/links.ts
});

test("whoever makes an invitation reads that the AI passes on how they seem", () => {
  // Only then may a mood be noted for them: see INVITES_TELL_OF_MOOD in core/rules.py.
  const one = readFileSync("app/(app)/people/[id]/connection.tsx", "utf8");
  const many = readFileSync("components/invite-added.tsx", "utf8");
  for (const screen of [one, many]) {
    const told = screen.search(/<p className=\{hint\}>\{(t|words\.account)\.ifToAi\}<\/p>/);
    assert.ok(told > 0);
    assert.ok(told < screen.indexOf("disabled={busy || !adult}")); // above the button
  }
});
