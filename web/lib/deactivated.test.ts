import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ApiError, explain, limitReached } from "./api.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** What somebody sees whose account the owner of the app deactivated. */

const show = async (me: unknown) => {
  const { Deactivated } = await import("../components/deactivated.tsx");
  return screen(Deactivated, {}, en, me);
};
const t = en.deactivated;

test("it says what doesn't work, what does, and how to write to us", async () => {
  const shown = await show({ deactivated: true });
  for (const part of Object.values(t)) assert.ok(shown.text().includes(part), part);
  assert.equal(shown.all("a")[0]!.props.href, "/settings");
  await shown.leave();
});

test("nobody else sees anything of it", async () => {
  for (const me of [null, { deactivated: false }, {}]) {
    const shown = await show(me);
    assert.equal(shown.text(), "");
    await shown.leave();
  }
});

test("it stands above every page with tabs, and a refusal anywhere says why", () => {
  const layout = readFileSync("app/(app)/layout.tsx", "utf8");
  assert.ok(layout.indexOf("<Deactivated />") < layout.indexOf("{children}\n          </main>"));
  const refused = new ApiError(403, "deactivated");
  assert.equal(limitReached(refused, en), t.title);
  assert.equal(explain(refused, "Something else", en), t.title);
  assert.equal(limitReached(new ApiError(403, "sign_in_first"), en), null);
});
