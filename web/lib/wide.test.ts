import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const web = path.join(import.meta.dirname, "..");
const files = ["app", "components"].flatMap((folder) =>
  readdirSync(path.join(web, folder), { recursive: true, encoding: "utf8" })
    .filter((file) => file.endsWith(".tsx"))
    .map((file) => path.join(folder, file)),
);

test("only the pages with tabs get wider, also in the tour: never a call or the setup", () => {
  const wide = files.filter((file) => /\sdata-wide[\s>=]/.test(readFileSync(path.join(web, file), "utf8")));
  assert.deepEqual(wide, [
    path.join("app", "(app)", "layout.tsx"),
    path.join("app", "tour", "tour-screen.tsx"),
  ]);
});
