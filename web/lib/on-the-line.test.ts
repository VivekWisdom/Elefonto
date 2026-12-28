import assert from "node:assert/strict";
import { test } from "node:test";
import { screen } from "./testing/screen.ts";
import { withSound } from "./testing/sound.ts";
import { en } from "./words/en.ts";

/** The line on Today while the AI has someone on the phone. */

withSound();
const { OnTheLineNow, OnTheLineSaid, useOnTheLine } = await import("../components/on-the-line.tsx");
function OnTheLine() {
  const found = useOnTheLine();
  return [found.help, found.on].map((people) => ({ type: OnTheLineNow, props: { people } })).concat({ type: OnTheLineSaid, props: found } as never);
}
const nani = { id: "0b8f4c1e-0000-4000-8000-000000000000", name: "Nani", help: null };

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

test("someone who may need help comes first, in red, and opens the alert", async () => {
  answer([nani, { id: "a", name: "Mammi", help: "h1" }]);
  const page = await screen(OnTheLine, {}, en, { has_line: true });
  page.leave();
  assert.deepEqual(page.all("a").map((link) => link.props.href), ["/help#h1", `/live#${nani.id}`]);
  assert.match(String(page.all("a")[0].props.className), /border-danger/);
  const said = page.all("p").map((one) => [one.props.role, one.text]);
  assert.deepEqual(said, [["alert", en.today.mayNeedHelp("Mammi")], ["status", en.live.title("Nani")]]);
});
