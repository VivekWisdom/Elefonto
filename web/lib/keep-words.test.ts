import assert from "node:assert/strict";
import { test } from "node:test";
import { effectOn, type Keep } from "./keep-words.ts";
import { ALL_LANGUAGES } from "./languages.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";

const at = (keep: Keep | null, endless = false) => ({ keep, any_saved: true, endless });

test("only a shorter time is said to count for what is saved already", () => {
  assert.equal(effectOn(at("30_days"), "year"), "longer");
  assert.equal(effectOn(at("30_days"), "until_deleted"), "longer");
  assert.equal(effectOn(at("year"), "until_deleted"), "longer");
  assert.equal(effectOn(at("year"), "30_days"), "shorter");
  assert.equal(effectOn(at("until_deleted", true), "year"), "shorter");
});

test("nothing is said when nothing changes for it", () => {
  assert.equal(effectOn(at("year"), "year"), null);
  assert.equal(effectOn(at("year"), null), null);
  assert.equal(effectOn({ ...at("year"), any_saved: false }, "30_days"), null);
});

test("switched on again, it says only what is sure", () => {
  assert.equal(effectOn(at(null), "30_days"), "shorter"); // no chat stays longer than that
  assert.equal(effectOn(at(null), "until_deleted"), "longer");
  assert.equal(effectOn(at(null, true), "year"), "shorter");
  assert.equal(effectOn(at(null), "year"), null);
});

test("without the switch, the old sentence says that no words are kept", () => {
  assert.equal(ALL_LANGUAGES.length, 11);
  assert.equal(en.setupKept.recordings, "Recordings or transcripts of calls");
  for (const words of [en, bn]) assert.notEqual(words.setupKept.recordings, words.kept.recordings);
});
