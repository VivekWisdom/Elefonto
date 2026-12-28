import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");

test("the tick for the AI stands above every button that keeps a line, and only for adults", () => {
  for (const path of ["components/keep-moment.tsx", "components/one-question.tsx"]) {
    const source = read(path);
    const [tick, save] = [source.indexOf("<MayBringUp"), source.lastIndexOf('type="submit"')];
    assert.ok(tick > 0 && tick < save, path);
    assert.match(source, /\{person\.is_adult && <MayBringUp/, path);
    assert.match(source, /for_ai: person\.is_adult && forAi/, path);
  }
});

test("a letter says that the AI won't use it, and asks for nothing", () => {
  const source = read("components/keep-letter.tsx");
  assert.match(source, /words\.moment\.where/);
  assert.doesNotMatch(source, /for_ai/);
});
