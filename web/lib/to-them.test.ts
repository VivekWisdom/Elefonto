import assert from "node:assert/strict";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES } from "./languages.ts";
import {
  APP_PAGE,
  MESSAGE_LINK,
  MESSAGE_PAGE,
  CONNECTS,
  messageAboutPhone,
  messageAsking,
  messageToConnect,
  messageWithApp,
  TEXT_PAGE,
  WRITTEN_DOWN,
} from "./to-them.ts";

test("every invitation to the app names the right people, and is worded in every language", () => {
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    assert.match(APP_PAGE[language].ready("Rohan"), /Rohan/, language);
    const message = messageWithApp(language, "Mammi", true);
    assert.match(message, /Mammi/, language);
    seen.add(message);
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

test("someone under 18 is asked to look at it with their parents", () => {
  for (const language of ALL_LANGUAGES) {
    const [adult, minor] = [true, false].map((is) => messageWithApp(language, "Mammi", is));
    assert.ok(minor.startsWith(adult) && minor.length > adult.length, language);
  }
});

test("the invitation to connect names them and says how long it works, in every language", () => {
  const seen = ALL_LANGUAGES.map((language) => messageToConnect(language, "Mammi", null));
  for (const message of seen) {
    assert.match(message, /Mammi/);
    assert.match(message, /7|৭/);
  }
  assert.equal(new Set(seen).size, ALL_LANGUAGES.length);
});

test("it speaks of writing too only where they can, and is hardly longer", () => {
  for (const app of [null, "https://example.com/app.apk"]) {
    const seen = ALL_LANGUAGES.map((language) => {
      const [calls, both] = [false, true].map((texts) => messageToConnect(language, "Mammi", app, texts));
      assert.equal(messageToConnect(language, "Mammi", app), calls);
      assert.ok(both.length > calls.length && both.length < calls.length + 25, language);
      return both;
    });
    assert.equal(new Set(seen).size, ALL_LANGUAGES.length);
  }
});

test("a message in the user's voice says before and after the press that an AI speaks", () => {
  for (const language of ALL_LANGUAGES) {
    const page = MESSAGE_PAGE[language];
    assert.match(page.ready("Rohan"), /Rohan/, language);
    assert.match(page.about("Rohan"), /AI.*AI/, language);
    assert.match(page.about("Rohan"), /Rohan/, language);
    assert.match(page.answerAbout("Rohan"), /AI.*Rohan/, language);
    assert.match(page.sent("Rohan"), /Rohan/, language);
    assert.match(page.invite("Mammi"), /Mammi.*AI.*AI.*7/, language);
  }
});

test("whoever answers reads beforehand that the other one keeps it until they delete it", () => {
  for (const language of ALL_LANGUAGES) {
    for (const said of [MESSAGE_PAGE[language].answerAbout("Rohan"), TEXT_PAGE[language].about("Rohan")]) {
      assert.equal(said.split("Rohan").length, 3, said);
      assert.doesNotMatch(said, /30|৩০|३०/);
    }
  }
});

test("a text says who gets the answer and that an AI checks it, and its link never speaks of a voice", () => {
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    const page = TEXT_PAGE[language];
    assert.match(page.about("Rohan"), /AI.*Rohan/, language);
    assert.ok(page.about("Rohan").length <= 160, language);
    assert.match(page.invite("Mammi"), /Mammi[^]*7/, language);
    assert.doesNotMatch(page.invite("Mammi"), /AI|undefined/, language); // nothing speaks it
    assert.ok(page.send.length <= 16 && page.write.length <= 24, language);
    seen.add(page.invite("Mammi"));
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

test("the button that ends messages and calls is short, and asks once more, in every language", () => {
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    const page = MESSAGE_LINK[language];
    assert.ok(page.stop.length <= 34 && page.stopYes.length <= 24, language);
    assert.ok(page.stopAsk.endsWith("?") && page.stopAsk.length <= 90, language);
    for (const text of Object.values(page)) seen.add(text);
  }
  assert.equal(seen.size, 5 * ALL_LANGUAGES.length);
});

test("asking for their yes names the AI and calls it one, and only an adult may chat with it", () => {
  for (const language of ALL_LANGUAGES) {
    const [adult, minor] = [true, false].map((is) => messageAsking(language, "Mammi", is, app.name));
    for (const message of [adult, minor]) {
      assert.match(message, /Mammi.*AI/, language);
      assert.doesNotMatch(message, /undefined|\$\{/, language);
    }
    // In English its name is the app's. In the others the name is in their own letters.
    assert.equal(adult.includes(`an AI called ${app.name}`), language === "en", language);
    assert.ok(!minor.includes(app.name), language);
  }
});

test("the message that asks for their yes is short enough to be read, also with all that may be in it", () => {
  for (const language of ALL_LANGUAGES) {
    const says = (...more: boolean[]) => messageAsking(language, "Mammi", true, app.name, ...more).length;
    assert.ok(says() <= 460 && says(true, true, true) <= 880, `${language}: ${says()}, ${says(true, true, true)}`);
  }
});

test("that an AI may connect the two, and that the recording may go on, is said in every language", () => {
  const recording = /recording|रिकॉर्डिंग|রেকর্ডিং|பதிவு|రికార్డింగ్|ರೆಕಾರ್ಡಿಂಗ್|റെക്കോർഡിങ്|रेकॉर्डिंग|રેકોર્ડિંગ|ਰਿਕਾਰਡਿੰਗ|ରେକର୍ଡିଂ/;
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    const asks = (adult: boolean, connects: boolean) =>
      messageAsking(language, "Mammi", adult, app.name, false, adult, adult, connects);
    const [before, after] = [asks(true, false), asks(true, true)];
    const more = CONNECTS[language];
    assert.ok(after.includes(` ${more} `) && !before.includes(more), language);
    assert.equal(after.length - before.length, more.length + 1, language);
    assert.match(more, recording, language);
    assert.ok(more.length <= 130 && after.length <= 1000, `${language}: ${more.length}, ${after.length}`);
    assert.equal(asks(false, true), asks(false, false), language); // nobody under 18 is rung
    assert.ok(messageAboutPhone(language, "Mammi", app.name, false, true).includes(more), language);
    seen.add(more);
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

test("that a chat is written down is said in every language, and only when it is so", () => {
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    const t = WRITTEN_DOWN[language];
    assert.match(t.writes("Rohan"), /AI.*Rohan|Rohan.*AI/, language);
    seen.add(t.writes("Rohan"));
    const asks = (adult: boolean, written: boolean) =>
      messageAsking(language, "Mammi", adult, app.name, written);
    assert.ok(asks(true, true).includes(` ${t.asking} `), language);
    assert.ok(!asks(true, false).includes(t.asking), language);
    assert.equal(asks(false, true), asks(false, false), language); // nobody under 18 chats
    for (const text of [t.dont, t.again, t.remove, t.removeYes]) {
      assert.ok(text.length <= 32, `${language}: ${text}`); // a button
    }
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

test("once there is an app, the invitation says where to get it before the link", () => {
  const app = "https://example.com/app.apk";
  const seen = ALL_LANGUAGES.map((language) => messageToConnect(language, "Mammi", app));
  for (const message of seen) assert.match(message, /Mammi[^]*Android[^]*https:\/\/example\.com\/app\.apk\n[^]*(7|৭)/);
  assert.equal(new Set(seen).size, ALL_LANGUAGES.length);
});
