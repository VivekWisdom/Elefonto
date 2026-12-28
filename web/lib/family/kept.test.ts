import assert from "node:assert/strict";
import { test } from "node:test";
import { familyLink, type Hosting, hosting, keepHosting, keepSeat, keptSeat, type Seat } from "./kept.ts";

function store() {
  const all = new Map<string, string>();
  return () => ({
    getItem: (key: string) => all.get(key) ?? null,
    setItem: (key: string, value: string) => void all.set(key, value),
    removeItem: (key: string) => void all.delete(key),
  });
}

const HOST: Hosting = { id: "1", code: "abc", host_key: "key", ends_at: "2026-12-29T10:00:00Z", language: "ta" };
const SEAT: Seat = { code: "abc", seat: "seat", name: "Amma", language: "ta" };

test("whoever made the link finds it again until the day is over", () => {
  const own = store();
  keepHosting(HOST, own);
  assert.deepEqual(hosting(new Date("2026-12-29T09:59:00Z"), own), HOST);
  assert.equal(hosting(new Date("2026-12-29T10:00:00Z"), own), null);
  assert.equal(hosting(new Date("2026-12-28T10:00:00Z"), own), null); // and it isn't kept any longer
});

test("a seat belongs to one link only", () => {
  const own = store();
  keepSeat(SEAT, own);
  assert.deepEqual(keptSeat("abc", own), SEAT);
  assert.equal(keptSeat("another", own), null);
  keepSeat(null, own);
  assert.equal(keptSeat("abc", own), null);
});

test("a browser that keeps nothing, or something odd, is no reason to fail", () => {
  const refuses = () => {
    throw new Error("SecurityError");
  };
  keepHosting(HOST, refuses);
  assert.equal(hosting(new Date(), refuses), null);
  for (const odd of ["{", "null", "3", "[]", '{"code":"abc","seat":"s","name":"A","language":"xx"}']) {
    const own = store();
    own().setItem("family-seat", odd);
    own().setItem("family-host", odd);
    assert.equal(keptSeat("abc", own), null);
    assert.equal(hosting(new Date(), own), null);
  }
});

test("the code of a link never reaches a server", () => {
  const link = new URL(familyLink("abc", "https://example.test/people/family"));
  assert.equal(link.pathname + link.search, "/family");
  assert.equal(link.hash, "#abc");
});
