import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { en } from "./words/en.ts";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const screen = read("app/guide/guide-screen.tsx");

test("the guide shows every text it has", () => {
  for (const key of Object.keys(en.guide)) assert.ok(screen.includes(`{t.${key}}`), key);
});

test("what doesn't work, and that this is no emergency service, is always said", () => {
  const folds = screen.slice(screen.indexOf("<Fold"), screen.lastIndexOf("</Fold>"));
  assert.doesNotMatch(folds, /t\.limit/);
  const help = folds.slice(folds.indexOf("title={t.help}"), folds.indexOf("title={t.voice}"));
  assert.doesNotMatch(screen, /&& \(? ?<section/);
  assert.match(help, /\{t\.helpText\}.*\{words\.help\.limits\}/);
});

test("every button leads to a page, and only for someone who has a space", () => {
  const all = [...screen.matchAll(/(\{me && )?<Open to="([^"]+)"/g)];
  assert.ok(all.length >= 6);
  for (const [, guarded, to] of all) {
    assert.ok(guarded, to);
    assert.ok(existsSync(new URL(`../app/(app)${to}/page.tsx`, import.meta.url)) || existsSync(new URL(`../app${to}/page.tsx`, import.meta.url)), to);
  }
});

test("it is linked from the landing page and Settings, and never asks for the microphone", () => {
  assert.match(read("components/landing/menu.tsx"), /href="\/guide"/);
  assert.match(read("app/(app)/settings/settings-screen.tsx"), /href="\/guide"/);
  assert.doesNotMatch(screen + read("app/guide/pictures.tsx"), /getUserMedia|livekit|useRecorder/i);
});

test("a language can be chosen, but not before we know whose page it is", () => {
  assert.match(screen, /\{asked && <LanguageChoice withoutSpace=\{!me\} \/>\}/);
  assert.match(screen, /asked && \(\s*<div[^>]*>\s*<TryMammi \/>\s*<p className=\{hint\}>\{words\.welcome\.kept\}<\/p>\s*<TryIt to="\/" \/>/);
});

test("the picture of adding someone shows the invitation, as their page does, and the elephant is in the guide where he is in the menu", () => {
  const pictures = read("app/guide/pictures.tsx");
  const add = pictures.slice(pictures.indexOf('case "add"'), pictures.indexOf('case "call"'));
  assert.match(add, /contactFile\.invite\(them\).*account\.inviteShort/);
  assert.match(screen, /\{me\?\.tell_stays && \( <Fold title=\{words\.tell\.open\}>/);
  assert.match(screen, /\{me\?\.can_send_messages && <p[^>]*>\{words\.family\.voiceAbout\}/);
});

test("on a computer it has two columns, and the footer is as wide as the window", () => {
  const main = screen.match(/<main className="([^"]+)"/)?.[1] ?? "";
  // `wide:` is only for the pages with tabs, so here it is the window's own width that counts.
  assert.match(main, /lg:grid .*lg:max-w-7xl/);
  assert.doesNotMatch(screen, /[\s"`]wide:/);
  assert.ok(screen.indexOf("<Footer") > screen.indexOf("</main>") && screen.includes("</main>"));
  assert.doesNotMatch(read("app/guide/page.tsx"), /<main|max-w-/);
});
