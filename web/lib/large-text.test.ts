import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");

// Measured in a browser with the root's text doubled, 390 px wide: `/`, `/try` and `/setup` in 11 languages.
test("with text twice as large nothing makes the page scroll sideways", () => {
  assert.match(read("components/logo/wordmark.tsx"), /`max-w-full shrink-0 /);
  assert.match(read("components/landing/landing.tsx"), /<header className="[^"]*\bflex-wrap\b/);
  assert.match(read("app/try/try-screen.tsx"), /<header className="[^"]*\bflex-wrap\b/);
  const rows = read("app/setup/setup-screen.tsx").match(/className="flex[^"]*justify-between[^"]*"/g)!;
  assert.equal(rows.length, 3); // one of them only on a computer
  for (const row of rows) assert.match(row, /\bflex-wrap\b/);
  assert.match(read("app/globals.css"), /body \{[^}]*overflow-wrap: break-word;/);
  const ui = read("lib/ui.ts");
  for (const name of ["pill", "chip"]) assert.match(ui, new RegExp(`const ${name} = ["\`][^"\`]*wrap-anywhere`), name);
});
