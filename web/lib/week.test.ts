import assert from "node:assert/strict";
import { test } from "node:test";
import {
  changeText,
  kindName,
  type Line,
  ownCalls,
  type Plan,
  planText,
  problemWithBusy,
  questions,
} from "./week.ts";
import { problemWith } from "./times.ts";
import { en } from "./words/en.ts";

const line: Line = {
  person_id: 1,
  name: "Mammi",
  caller: "you",
  caller_name: "Rohan",
  ask: "song",
  date: "2026-12-28",
  time: "16:30",
  time_there: "18:00",
};
const plan: Plan = {
  id: "p",
  starts: "2026-12-27",
  ends: "2027-01-02",
  changes: [],
  not_everywhere: [],
  lines: [line, { ...line, date: "2026-12-30", caller: "c1", caller_name: "Meera", time: null, time_there: null }],
  left_out: ["Chachu"],
};

test("no question has the same name in both lists", () => {
  const { family, friends } = en.question;
  assert.equal(Object.keys(questions(en)).length, Object.keys(family).length + Object.keys(friends).length);
});

test("the plan that is sent names the user, both clocks and one question", () => {
  const [title, first, second, ...more] = planText(plan, en).split("\n\n");
  assert.equal(title, "Who calls whom this week");
  assert.match(first, /Monday.*28.*4:30 PM \(6 PM where Mammi is\)\nRohan calls Mammi\nAsk: Which song/);
  assert.doesNotMatch(first, /\bYou call/);
  // Without a time that suits both, it says so and never invents one.
  assert.match(second, /Wednesday.*30[^:]*\nMeera calls Mammi\nAsk them what time suits\.\nAsk:/);
  assert.deepEqual(more, []); // whom it left out stays with the user
});

test("each kind of change is one line, and says for how long", () => {
  const names: Record<string, string> = { you: "You", c1: "Kavya", c2: "Arjun", p1: "Papa" };
  const text = (change: Parameters<typeof changeText>[0]) =>
    changeText(change, (key) => names[key], plan, en);
  const [monday, tuesday] = ["2026-12-28", "2026-12-29"];
  assert.match(text({ caller: "c1", until: "2026-12-31" }), /^Kavya: no time until Thursday.*31/);
  assert.match(text({ caller: "you", days: [monday, tuesday] }), /^You: no time on Monday.*28.*Tuesday.*29/);
  const week = { person_id: 1, until: plan.ends };
  assert.equal(text({ ...week, part: "morning" }), "Papa: would rather talk in the morning (this week)");
  assert.match(text({ ...week, until: tuesday, part: "evening" }), /in the evening \(until Tuesday.*29.*\)$/);
  assert.equal(text({ caller: "c1", until: plan.ends, to: "c2" }), "Arjun takes over Kavya’s calls (this week)");
  assert.equal(text({ caller: "c1", until: plan.ends, to: "you" }), "You take over Kavya’s calls (this week)");
  assert.match(text({ caller: "you", days: [monday], to: "c2" }), /^Arjun takes over your calls \(Monday.*28.*\)$/);
});

test("a question made from a recap can't get into the plan that is sent or saved", () => {
  const own = "How is the tulsi you planted?";
  const odd = { ...plan, lines: [{ ...line, ask: own }, { ...line, own, question: own }] };
  assert.doesNotMatch(planText(odd, en), /tulsi/);
  assert.equal(planText(odd, en).match(/Ask:/g)?.length, 1); // only the fixed one, by its name
  assert.doesNotMatch(JSON.stringify(questions(en)), /tulsi/); // what goes to "Use this plan"
});

test("it may show once for each person, and only on the user's own calls", () => {
  const lines = [
    { ...line, caller: "c1" },
    line,
    { ...line, date: "2026-12-31" },
    { ...line, person_id: 2, caller: "c1" },
    { ...line, person_id: 3 },
  ];
  assert.deepEqual([...ownCalls({ ...plan, lines })], [1, 4]);
});

test("a club has a name, and its times may go on past midnight", () => {
  assert.deepEqual(
    (["family", "friends", "club"] as const).map((kind) => kindName(kind, en)),
    ["Family", "Friends", "Club"],
  );
  const problem = (from: string, to: string, days = [5]) => problemWithBusy([{ days, from, to }], en);
  assert.equal(problem("18:00", "20:00"), null);
  assert.equal(problem("22:00", "01:00"), null);
  assert.equal(problem("18:00", "18:00"), en.times.wrongOrder);
  assert.equal(problem("18:00", ""), en.times.noClock);
  assert.equal(problem("18:00", "20:00", []), en.times.noDays);
  assert.equal(problemWithBusy([], en), null);
});

test("what suits someone may be at any hour, also past midnight for who works at night", () => {
  const problem = (from: string, to: string) =>
    problemWith({ usual: [{ days: [0], from, to }], once: [], away: [] }, en);
  assert.equal(problem("22:00", "04:00"), null);
  assert.equal(problem("03:00", "05:00"), null);
  assert.equal(problem("22:00", "22:00"), en.times.wrongOrder);
});
