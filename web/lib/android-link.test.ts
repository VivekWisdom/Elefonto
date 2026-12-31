import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const read = (path: string) => readFileSync(path, "utf8");

test("the top and the end of the front page lead to the Android app, but never inside that app", () => {
  for (const path of ["components/landing/menu.tsx", "components/footer.tsx"]) assert.match(read(path), /<AndroidLink\s/);
  const link = read("components/android-link.tsx");
  assert.match(link, /useInPhoneApp\(\) \|\| !linkToShare\(ofThisSite\(app\)\)\) return null/);
  assert.match(link, /<a href=\{GET\}/); // Next would fetch a Link ahead of a press
});
