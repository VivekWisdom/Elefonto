import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");

test("a keyboard starts at the top of a page that was opened from another one", () => {
  const fresh = read("components/fresh.tsx");
  assert.match(fresh, /<Fragment key=\{useRouter\(\)\.bfcacheId\}> <Top \/> \{children\}/);
  assert.match(fresh, /if \(openedByBrowser\(\)\) return;/);
  assert.match(fresh, /now !== document\.body && now\.checkVisibility\(\)\) return;/); // the page's own choice wins
  assert.match(fresh, /tabIndex=\{-1\} className="absolute outline-none"/); // it takes no room and isn't a stop
});

test("whatever a keyboard can reach shows where it is", () => {
  assert.match(read("app/globals.css"), /:where\(a, button, summary, input, select, textarea\):focus-visible \{ outline: 4px solid/);
});
