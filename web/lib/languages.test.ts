import assert from "node:assert/strict";
import { test } from "node:test";
import { ALL_LANGUAGES, nameInList } from "./languages.ts";
import { en } from "./words/en.ts";

test("a list names each language in its own letters and in English", () => {
  assert.equal(nameInList("kn"), "ಕನ್ನಡ (Kannada)");
  assert.equal(nameInList("en"), "English");
  for (const one of ALL_LANGUAGES) assert.ok(nameInList(one).includes(en.callLanguages[one]), one);
});
