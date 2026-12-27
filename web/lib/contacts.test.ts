import assert from "node:assert/strict";
import { test } from "node:test";
import {
  addTicked,
  canPickContacts,
  hasName,
  pickContacts,
  type Row,
  tidy,
  whatsAppDigits,
  whatsAppLink,
} from "./contacts.ts";

const DIDI = { name: "Didi", phone: "00000 00001" };

test("nameless and repeated contacts are left out", () => {
  const twice = [DIDI, { ...DIDI, name: " Didi " }, { name: " ", phone: "1" }];
  assert.deepEqual(tidy(twice), [DIDI]);
  assert.equal(tidy([DIDI, { ...DIDI, phone: "2" }]).length, 2); // two people with one name
});

test("without a picker nothing is offered", () => {
  assert.equal(canPickContacts(), false);
});

test("in the app, only its answer to our question is heard", () => {
  const sent: string[] = [];
  const window = new EventTarget();
  Object.assign(globalThis, {
    window,
    ReactNativeWebView: { postMessage: (message: string) => sent.push(message) },
  });
  const heard: unknown[] = [];
  const answer = () =>
    window.dispatchEvent(
      new CustomEvent("phone-app", { detail: { type: "contacts", people: [DIDI] } }),
    );
  answer(); // nobody asked
  pickContacts((people) => heard.push(people));
  assert.deepEqual(sent, ['{"type":"pick-contacts"}']);
  answer();
  answer();
  assert.deepEqual(heard, [[DIDI]]);
});

test("a name from a phone becomes one that a call can say", () => {
  const name = (text: string) => tidy([{ name: text, phone: "" }])[0]?.name;
  assert.equal(name("Dr. A.K. Rao"), "Dr A K Rao");
  assert.equal(name("Didi  <home>!"), "Didi home");
  assert.equal(name("🙂".repeat(50)), "🙂".repeat(40));
  assert.equal(name("..."), undefined);
});

test("a name is found by any part of it", () => {
  assert.ok(hasName({ name: "Renée Rao" }, " rao "));
  assert.ok(hasName({ name: "Renée Rao" }, "renee"));
  assert.ok(hasName({ name: "दीदी" }, "दी"));
  assert.ok(hasName({ name: "Didi" }, ""));
  assert.ok(!hasName({ name: "Didi" }, "rao"));
});

const ABOUT = { relation: "sister", age_group: "40_59", timezone: "Asia/Kolkata" };

test("only ticked people are sent, and never a number", async () => {
  const rows: Row[] = [
    { ...DIDI, ...ABOUT, ticked: true },
    { name: "Stranger", phone: "00000 00002", ...ABOUT, ticked: false },
    { name: "Mama", phone: "00000 00003", ...ABOUT, relation: "uncle", ticked: true },
  ];
  const sent: object[] = [];
  const done: string[] = [];
  const send = async (json: object) => sent.push(json);
  await addTicked(rows, "ta", send, (row, id) => done.push(`${row.name} ${id}`));
  assert.deepEqual(sent, [
    { name: "Didi", ...ABOUT, language: "ta" },
    { name: "Mama", ...ABOUT, relation: "uncle", language: "ta" },
  ]);
  assert.deepEqual(done, ["Didi 1", "Mama 2"]);
  assert.ok(!JSON.stringify(sent).includes("00000"));
});

test("when one can't be saved, those before are done and nobody after is sent", async () => {
  const rows = ["A", "B", "C"].map((name) => ({ name, phone: "", ...ABOUT, ticked: true }));
  const done: string[] = [];
  const send = async ({ name }: { name: string }) => {
    if (name === "B") throw new Error("no");
  };
  await assert.rejects(addTicked(rows, "hi", send, ({ name }) => done.push(name)));
  assert.deepEqual(done, ["A"]);
});

test("WhatsApp gets a number only when its country is sure", () => {
  // Made up, and put together here so that no whole number is written down.
  const mobile = `9${"0".repeat(9)}`;
  const india = "Asia/Kolkata";
  for (const written of [
    mobile,
    `0${mobile}`,
    `91${mobile}`,
    `+91 ${mobile.slice(0, 5)}-${mobile.slice(5)}`,
    `0091${mobile}`,
    `\u202a+91\u00a0${mobile}\u202c`,
  ]) {
    assert.equal(whatsAppDigits(written, india), `91${mobile}`, written);
  }
  const other = `1${"5".repeat(10)}`;
  assert.equal(whatsAppDigits(`+${other}`, india), other);
  // In another country, a number without a code could belong to anyone.
  assert.equal(whatsAppDigits(mobile, "America/New_York"), null);
  for (const wrong of ["", "112", "1800 000 000", "+91 080 0000 0000", "00", "+", "a", `${mobile},1`, "+123"]) {
    assert.equal(whatsAppDigits(wrong, india), null, wrong);
  }
});

test("the link opens a chat with the words filled in", () => {
  const link = new URL(whatsAppLink("910", "नमस्ते & hi\nhttps://example.com/connect#a"));
  assert.equal(link.origin + link.pathname, "https://wa.me/910");
  assert.equal(link.searchParams.get("text"), "नमस्ते & hi\nhttps://example.com/connect#a");
  assert.equal(link.hash, "");
});
