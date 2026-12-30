import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { COUNTED, isCounted, withoutCodes } from "./visits.ts";

const site = "https://example.test";
const sent = (path: string) => withoutCodes({ type: "pageview", url: site + path })?.url ?? null;

test("only pages that are open to everyone are counted", () => {
  const folders = readdirSync(new URL("../app", import.meta.url), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
  for (const folder of COUNTED) assert.ok(folders.includes(folder), folder);
  // A new page isn't counted until someone decides that it may be.
  assert.deepEqual(
    folders.filter((folder) => !isCounted(folder)).sort(),
    ["(app)", "app", "call", "connect", "family", "help", "join", "judges", "message", "phone", "ring", "setup", "suggest-language", "sw.js", "talk"],
  );
  assert.equal(isCounted(null), false);
});

test("no code and no question in an address is sent", () => {
  assert.equal(sent("/"), `${site}/`);
  assert.equal(sent("/try?language=ta#secret"), `${site}/try`);
  assert.equal(sent("/?code=secret"), `${site}/`);
});

test("a private link is never sent, whatever asks for it", () => {
  for (const path of ["/call?in=hi#id", "/message#code", "/connect#code", "/family#code", "/help#id", "/people/12", "/ring?person=12", "/phone?person=12", "/join#id"])
    assert.equal(sent(path), null, path);
});

test("visits are counted only online, and the privacy page says so", () => {
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  assert.match(read("app/layout.tsx"), /\{online && <Visits \/>\}/);
  assert.match(read("app/privacy/page.tsx"), /"Visits to the pages that are open to everyone"/);
});
