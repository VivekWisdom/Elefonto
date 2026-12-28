import assert from "node:assert/strict";
import { test } from "node:test";
import { codeIn, connectCode, pageBehind, pageInLink, signInCode, startAt } from "./links.ts";

test("the code is found in both kinds of link, and in a pasted message", () => {
  assert.equal(codeIn("https://example.com/app?code=abc-123"), "abc-123");
  assert.equal(codeIn("https://older.example.com/app?code=abc-123"), "abc-123"); // sent before a move
  assert.equal(codeIn("anyscheme://pair?code=abc-123"), "abc-123");
  assert.equal(codeIn("Here it is: https://example.com/app?x=1&code=a%2Fb#top Bye"), "a/b");
});

test("anything else has no code", () => {
  for (const text of [null, undefined, "", "abc-123", "https://example.com/app", "?code=", "?code=%E0"]) {
    assert.equal(codeIn(text), null, String(text));
  }
});

test("signing in comes back by its own link, which is no invite", () => {
  const url = "anyscheme://signed-in?code=Ab_1-x";
  assert.equal(signInCode(url, "anyscheme"), "Ab_1-x");
  assert.equal(codeIn(url), null);
  for (const other of [
    null,
    "anyscheme://pair?code=abc",
    "otherscheme://signed-in?code=abc",
    "https://example.com/signed-in?code=abc",
    "anyscheme://signed-in?code=abc&more=1",
    "anyscheme://signed-in?code=",
  ]) {
    assert.equal(signInCode(other, "anyscheme"), null, String(other));
  }
});

test("an invitation between accounts opens our own page, from our own address only", () => {
  const code = (url: string | null) => connectCode(url, "anyscheme", "https://example.com");
  assert.equal(code("https://example.com/connect#Ab_1-x"), "Ab_1-x");
  assert.equal(code("anyscheme://connect?invite=Ab_1-x"), "Ab_1-x");
  assert.equal(code("Hello!\nhttps://example.com/connect#Ab_1-x\nBye"), "Ab_1-x");
  for (const other of [
    null,
    "",
    "https://example.com/connect",
    "https://example.com/connect#",
    "https://elsewhere.example/connect#Ab_1-x",
    "https://example.com.elsewhere.example/connect#Ab_1-x",
    "https://example.com/connect#a/../../b",
    'https://example.com/connect#a"b',
    "otherscheme://connect?invite=Ab_1-x",
  ]) {
    assert.equal(code(other), null, String(other));
  }
  // Neither kind of link is taken for the other.
  assert.equal(codeIn("https://example.com/connect#Ab_1-x"), null);
  assert.equal(codeIn("anyscheme://connect?invite=Ab_1-x"), null);
  assert.equal(code("https://example.com/app?code=Ab_1-x"), null);
  assert.equal(startAt("https://example.com", "Ab_1-x"), "https://example.com/connect#Ab_1-x");
  assert.equal(startAt("https://example.com", null), "https://example.com/");
});

test("a pressed line opens only the few pages of ours that it may", () => {
  const live = "/live#0b8f4c1e-0000-4000-8000-000000000000";
  assert.equal(pageBehind({ open: live, "google.message_id": "1" }), live);
  assert.equal(pageBehind({ open: "/people/7" }), "/people/7");
  const long = live.replace("live", "long-call");
  assert.equal(pageBehind({ open: long }), long);
  for (const open of ["/settings", "//elsewhere.example", "https://elsewhere.example", "/people/7?x", "/live#", "/long-call#", 5, null]) {
    assert.equal(pageBehind({ open }), null, String(open));
  }
  assert.equal(pageBehind(null), null);
  assert.equal(pageBehind({}), null);
});

test("the phone's own notice about a long call opens the page about it", () => {
  assert.equal(pageInLink("anyscheme://long-calls", "anyscheme"), "/long-calls");
  for (const other of [null, "", "otherscheme://long-calls", "anyscheme://long-calls/../settings", "https://example.com/long-calls"]) {
    assert.equal(pageInLink(other, "anyscheme"), null, String(other));
  }
});
