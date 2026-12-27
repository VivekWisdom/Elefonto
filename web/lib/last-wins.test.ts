import assert from "node:assert/strict";
import { test } from "node:test";
import { lastWins } from "./last-wins.ts";

/** A server that answers only when told to. */
function slow() {
  const asked: { value: string; answer: (error?: Error) => void }[] = [];
  const save = lastWins<string>(
    (value) =>
      new Promise<void>((resolve, reject) =>
        asked.push({ value, answer: (error) => (error ? reject(error) : resolve()) }),
      ),
  );
  return { asked, save, values: () => asked.map(({ value }) => value) };
}
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("one at a time, and of those that waited only the last", async () => {
  const { asked, save, values } = slow();
  const all = [save("a"), save("b"), save("c")];
  await settle();
  assert.deepEqual(values(), ["a"]);
  asked[0].answer();
  await settle();
  assert.deepEqual(values(), ["a", "c"]);
  asked[1].answer();
  await Promise.all(all);
  void save("d");
  assert.deepEqual(values(), ["a", "c", "d"]);
});

test("only the failure of the last one counts, and the next one still goes", async () => {
  const { asked, save, values } = slow();
  const first = save("a");
  void save("b");
  asked[0].answer(new Error("no"));
  await settle();
  asked[1].answer();
  await first;
  const third = save("c");
  asked[2].answer(new Error("no"));
  await assert.rejects(third);
  void save("d");
  assert.deepEqual(values(), ["a", "b", "c", "d"]);
});
