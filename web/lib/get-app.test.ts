import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { GET, linkToShare, whereGetLeads } from "./get-app.ts";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const site = "https://example.org";
const build = "https://example.com/builds/9.apk";

test("without a download no screen speaks of it, and the link leads to the landing page", () => {
  for (const nowhere of ["", "http://example.com/a.apk", "soon"]) {
    assert.equal(linkToShare({ site, android: nowhere }), null);
    assert.equal(whereGetLeads(nowhere), "/welcome");
  }
  assert.match(read("components/share-app.tsx"), /if \(!link\) return null;/);
});

test("with a download people share our own address, the same for every build", () => {
  assert.equal(linkToShare({ site, android: build }), "https://example.org/get");
  assert.equal(whereGetLeads(build), build);
  assert.equal(linkToShare({ ...app, android: build }), `${app.site}${GET}`);
});

test("the way there is never kept by a browser, or the next build would not be found", () => {
  assert.match(
    read("next.config.ts"),
    /source: GET, destination: whereGetLeads\(app\.android\), permanent: false/,
  );
});

test("in the phone app the app opens the share sheet, and nobody is told to get what they have", () => {
  const line = read("components/share-app.tsx");
  assert.match(line, /if \(inApp\) return tellApp\(\{ type: "share", text: to \}\);/);
  assert.match(line, /\{!inApp && \( <a href=\{GET\}/);
  assert.doesNotMatch(line, /https?:\/\//);
});
