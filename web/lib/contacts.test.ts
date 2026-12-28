import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  addTicked,
  calledOf,
  canPickContacts,
  givesList,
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
  assert.deepEqual(heard, [{ people: [DIDI], chosen: true, allowed: true }]);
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

const SHARED = { language: "ta", timezone: "Asia/Kolkata" };

test("only ticked people are sent, and never a number", async () => {
  const rows: Row[] = [
    { ...DIDI, ticked: true },
    { name: "Stranger", phone: "00000 00002", ticked: false },
    { name: "Mama", phone: "00000 00003", ticked: true },
  ];
  const sent: object[] = [];
  const done: string[] = [];
  const send = async (json: object) => sent.push(json);
  await addTicked(rows, SHARED, send, (row, id) => done.push(`${row.name} ${id}`));
  assert.deepEqual(sent, [
    { name: "Didi", ...SHARED, adult: true },
    { name: "Mama", ...SHARED, adult: true },
  ]);
  assert.deepEqual(done, ["Didi 1", "Mama 2"]);
  assert.ok(!JSON.stringify(sent).includes("00000"));
});

test("when one can't be saved, those before are done and nobody after is sent", async () => {
  const rows = ["A", "B", "C"].map((name) => ({ name, phone: "", ticked: true }));
  const done: string[] = [];
  const send = async ({ name }: { name: string }) => {
    if (name === "B") throw new Error("no");
  };
  await assert.rejects(addTicked(rows, SHARED, send, ({ name }) => done.push(name)));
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

test("only an app that knows the list is asked for it, and nobody in it is ticked by itself", () => {
  assert.deepEqual([null, "0.3.9", "0.4.0", "0.4.1", "0.10.0", "1.0"].map(givesList), [false, false, false, true, true, true]);
});

test("the name that is saved is the one the user gave, not the one in the contacts", async () => {
  const rows: Row[] = [
    { name: "Ravi Office 2", phone: "00000 00004", ticked: true, called: " Ravi. " },
    { ...DIDI, ticked: true },
  ];
  const sent: { name: string }[] = [];
  await addTicked(rows, SHARED, async (json) => sent.push(json), () => {});
  assert.deepEqual(sent.map(({ name }) => name), ["Ravi", "Didi"]);
  assert.ok(!JSON.stringify(sent).includes("Office"));
  assert.equal(calledOf({ ...rows[0], called: " .. " }), ""); // then nobody can be added
});

test("they are asked for the names after ticking, before anything is saved", () => {
  const code = readFileSync(new URL("../components/from-contacts.tsx", import.meta.url), "utf8");
  const [naming, ticking] = [code.indexOf("if (naming) {"), code.indexOf("setNaming(true)")];
  assert.ok(naming > 0 && ticking > naming);
  // Only the step with the names saves.
  assert.equal(code.split("onSubmit={add}").length, 2);
  assert.ok(code.indexOf("onSubmit={add}") > naming && code.indexOf("onSubmit={add}") < ticking);
  assert.match(code, /disabled=\{busy \|\| !adults \|\| !chosen\.every\(calledOf\)\}/);
});
