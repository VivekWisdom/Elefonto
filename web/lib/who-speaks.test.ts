import assert from "node:assert/strict";
import { test } from "node:test";
import { asksWhoSpeaks, saveAndDraft } from "./who-speaks.ts";

const no = (detail: unknown) => Object.assign(new Error("HTTP 422"), { detail });

/** Writes down what was asked for. Whatever is an error fails. */
function server(saved: unknown, draft: unknown) {
  const steps: string[] = [];
  const answer = (step: string, found: unknown) => async () => {
    steps.push(step);
    if (found instanceof Error) throw found;
    return found;
  };
  return { steps, save: answer("save", saved), draft: answer("draft", draft) };
}

test("only one refusal asks who is speaking", () => {
  assert.equal(asksWhoSpeaks(no("who_speaks")), true);
  for (const other of [no("not_translated"), no(["who_speaks"]), new Error("who_speaks"), null, undefined]) {
    assert.equal(asksWhoSpeaks(other), false);
  }
});

test("the choice is saved first, and then the draft is asked for by itself", async () => {
  const { steps, save, draft } = server(undefined, "मैं आऊँगी");
  assert.deepEqual(await saveAndDraft(save, draft), { draft: "मैं आऊँगी" });
  assert.deepEqual(steps, ["save", "draft"]);
});

test("a choice that wasn't saved asks for nothing", async () => {
  const down = no(null);
  const { steps, save, draft } = server(down, "मैं आऊँगी");
  assert.deepEqual(await saveAndDraft(save, draft), { unsaved: down });
  assert.deepEqual(steps, ["save"]);
});

test("it asks only once, also when that is refused for the same reason", async () => {
  for (const reason of [no("not_translated"), no("who_speaks")]) {
    const { steps, save, draft } = server(undefined, reason);
    assert.deepEqual(await saveAndDraft(save, draft), { refused: reason });
    assert.deepEqual(steps, ["save", "draft"]);
  }
});
