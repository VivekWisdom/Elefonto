import assert from "node:assert/strict";
import { test } from "node:test";
import { screen } from "./testing/screen.ts";
import { withSound } from "./testing/sound.ts";
import { en } from "./words/en.ts";

/** The line on Today while the AI has someone on the phone. */

withSound();
const { OnTheLine } = await import("../components/on-the-line.tsx");
const nani = { id: "0b8f4c1e-0000-4000-8000-000000000000", name: "Nani" };

let asked: string[] = [];
function answer(found: object) {
  asked = [];
  globalThis.fetch = (async (path: string) => {
    asked.push(path);
    return Response.json(found);
  }) as typeof fetch;
}

test("it says who is on the phone, and opens the page of the call", async () => {
  answer([nani]);
  const page = await screen(OnTheLine, {}, en, { has_line: true });
  page.leave();
  assert.ok(page.text().includes(en.live.title("Nani")));
  assert.deepEqual(page.all("a").map((link) => link.props.href), [`/live#${nani.id}`]);
});

test("nothing is there while nobody is on the phone, or without a line", async () => {
  answer([]);
  const page = await screen(OnTheLine, {}, en, { has_line: true });
  page.leave();
  assert.equal(page.all("a").length, 0);
  answer([nani]);
  const other = await screen(OnTheLine, {}, en, { has_line: false });
  other.leave();
  assert.deepEqual([other.all("a").length, asked], [0, []]);
});
