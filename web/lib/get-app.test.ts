import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { GET, linkToShare, ofThisSite, onTestSite, whereGetLeads } from "./get-app.ts";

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
    /source: GET, destination: whereGetLeads\(download\.android\), permanent: false/,
  );
});

test("in the phone app the app opens the share sheet, and nobody is told to get what they have", () => {
  const line = read("components/share-app.tsx");
  assert.match(line, /if \(inApp\) return tellApp\(\{ type: "share", text: to \}\);/);
  assert.match(line, /\{!inApp && \( <a href=\{GET\}/);
  assert.doesNotMatch(line, /https?:\/\//);
});

const both = { site, android: build, testSite: "https://test.example.org", testAndroid: "https://example.com/builds/test.apk" };

test("the test site leads to its own app, and the live site never does", () => {
  const live = ofThisSite(both, "");
  assert.deepEqual(live, { site, android: build });
  const tested = ofThisSite(both, "1");
  assert.equal(linkToShare(tested), "https://test.example.org/get");
  assert.equal(whereGetLeads(tested.android), both.testAndroid);
  assert.equal(linkToShare(ofThisSite({ ...both, testAndroid: "" }, "1")), null, "never the live app in its place");
});

test("only a site that Vercel doesn't call the live one is the test site", () => {
  assert.equal(onTestSite("preview"), "1");
  for (const other of ["production", "development", undefined]) assert.equal(onTestSite(other), "");
});

test("every way to the app goes by the site it stands on", () => {
  assert.match(read("next.config.ts"), /ON_TEST_SITE,/);
  assert.match(read("next.config.ts"), /ofThisSite\(app, ON_TEST_SITE\)/);
  for (const file of ["components/share-app.tsx", "components/android-link.tsx"]) {
    assert.match(read(file), /linkToShare\(ofThisSite\(app\)\)/, file);
  }
  assert.match(read("lib/invitation.ts"), /ofThisSite\(app\)/);
  assert.ok(app.testSite.startsWith("https://") && app.testAndroid !== app.android);
});
