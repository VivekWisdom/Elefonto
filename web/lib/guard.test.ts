import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { forToday, newSigns, type StrangerCall } from "./guard.ts";
import { ALL_LANGUAGES, type Language } from "./languages.ts";
import { saysOf } from "./notifications.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";
import { fromFlat } from "./words/flat.ts";
import { localeOf, type Words } from "./words/index.ts";

const python = (path: string) =>
  readFileSync(new URL(`../../backend/src/elefonto/${path}`, import.meta.url), "utf8");
const core = python("core/guard.py");

function wordsOf(language: Language): Words {
  if (language === "en" || language === "bn") return { en, bn }[language];
  const file = new URL(`./words/more/${language}.json`, import.meta.url);
  return fromFlat(JSON.parse(readFileSync(file, "utf8")), language, localeOf(language));
}

/** The values of a Python StrEnum. */
function valuesOf(name: string) {
  const body = core.split(`class ${name}(StrEnum):`)[1].split("\n\n\n")[0];
  return [...body.matchAll(/^ {4}[A-Z_]+ = "(\w+)"/gm)].map(([, value]) => value).sort();
}

test("there is a sentence for each sign, reason and end that the server knows", () => {
  const { guard } = wordsOf("en");
  assert.deepEqual(Object.keys(guard.sign).sort(), valuesOf("Sign"));
  assert.deepEqual(Object.keys(guard.why).sort(), valuesOf("Why"));
  assert.deepEqual(Object.keys(guard.outcome).sort(), valuesOf("Outcome"));
});

test("a phone and a browser say the same", () => {
  const rings = python("rings.py");
  const table = (name: string) => rings.split(`\n${name} = {`)[1].split("\n}\n")[0];
  for (const language of ALL_LANGUAGES) {
    const words = wordsOf(language);
    assert.ok(table("STRANGER").includes(`"${words.guard.stranger}"`), language);
    const says = saysOf(words);
    for (const kind of ["away", "worry", "message", "danger"] as const) {
      const part = table("GUARD").split(`"guard_${kind}": {`)[1].split("\n    },")[0];
      assert.ok(part.includes(`"${words.guard.says[kind]}"`), `${language} ${kind}`);
      assert.equal(says[`guard_${kind}`], words.guard.says[kind]);
    }
    assert.ok(says.guard_rings);
  }
});

test("the warning never advises more than it may, and names both numbers", () => {
  for (const language of ALL_LANGUAGES) {
    const { guard } = wordsOf(language);
    assert.match(guard.fraudLine, /1930.*112/, language);
  }
  assert.match(wordsOf("en").guard.warning, /^Don’t pay or share a code until you have talked to your family\./);
});

const NOW = Date.parse("2026-12-29T12:00:00Z");
const call = (id: string, more: Partial<StrangerCall> = {}): StrangerCall => ({
  id,
  created_at: "2026-12-29T10:00:00Z",
  language: "en",
  name: null,
  outcome: "message",
  signs: [],
  worrying: false,
  unchecked: false,
  message: null,
  ...more,
});

test("Today shows danger first, and nothing that needs nobody", () => {
  const found = forToday(
    [
      call("message"),
      call("through", { outcome: "put_through" }),
      call("wrong", { outcome: "wrong_number" }),
      call("hung up", { outcome: "hung_up", worrying: true }),
      call("danger", { outcome: "emergency" }),
      call("old", { outcome: "emergency", created_at: "2026-12-20T10:00:00Z" }),
    ],
    NOW,
  );
  assert.deepEqual(found.map(({ id }) => id), ["danger", "message", "hung up"]);
});

test("a step names only what is new", () => {
  assert.deepEqual(newSigns(["code"], ["code", "threat"]), ["threat"]);
});
