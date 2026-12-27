import assert from "node:assert/strict";
import { test } from "node:test";
import { CALL_LANGUAGE, type CallLanguage } from "./call-languages.ts";
import { inOtherLetters } from "./letters.ts";

test("a name in the letters of the call needs no advice", () => {
  for (const [language, { them, you }] of Object.entries(CALL_LANGUAGE)) {
    assert.equal(inOtherLetters(them, language as CallLanguage), false, language);
    assert.equal(inOtherLetters(you, language as CallLanguage), false, language);
  }
});

test("a name in other letters does", () => {
  assert.ok(inOtherLetters("Mammi", "hi"));
  assert.ok(inOtherLetters("मम्मी", "en"));
  assert.ok(inOtherLetters("मम्मी ji", "hi"));
  assert.ok(inOtherLetters("মাম্মি", "od"));
});

test("nothing typed, or only spaces and signs, needs none", () => {
  for (const name of ["", "  ", "-", "2"]) assert.equal(inOtherLetters(name, "hi"), false);
});
