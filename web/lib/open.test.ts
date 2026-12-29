import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { CHECKS, LIMITS, RULES } from "../app/open/lists.ts";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const readme = read("../README.md");
const part = (heading: string) => readme.split(`\n## ${heading}\n`)[1]!.split("\n## ")[0]!.split("\n");
const plain = (text: string) =>
  text.replace(/ \(\[how\]\([^)]*\)\)/g, "").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replaceAll("`", "");
const points = (heading: string) =>
  part(heading).filter((line) => line.startsWith("- ")).map((line) => plain(line.slice(2)));

test("the open page says the same as the README", () => {
  assert.deepEqual(RULES, points("Rules held in code"));
  assert.deepEqual(LIMITS, points("What doesn't work yet"));
  const rows = part("Tests").filter((line) => line.startsWith("|")).slice(2);
  assert.deepEqual(CHECKS, rows.map((line) => line.split("|").slice(1, -1).map((cell) => plain(cell.trim()))));
});

test("the footer leads everywhere, and only the open page leads to the code", () => {
  const footer = read("components/footer.tsx");
  for (const to of ["/guide", "/open", "/privacy", "/terms"]) assert.ok(footer.includes(`["${to}"`), to);
  for (const page of ["app/open/page.tsx", "app/privacy/page.tsx", "app/terms/page.tsx"]) {
    assert.ok(read(page).includes("<Footer words={en} />"), page);
  }
  for (const page of ["components/landing/landing.tsx", "components/landing/promises.tsx", "components/footer.tsx"]) {
    assert.doesNotMatch(read(page), /github|app\.code/i, page);
  }
  assert.ok(read("app/open/page.tsx").includes("href={app.code}"));
  for (const address of [app.code, ...Object.values(app.social).filter(Boolean)]) assert.match(address, /^https:\/\//);
});
