import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };

/** What Expo itself makes of app.config.ts, without anything set on this computer. */
function config(more: Record<string, string> = {}, type: string[] = []) {
  const env: NodeJS.ProcessEnv = { ...process.env, EXPO_NO_DOTENV: "1", EXPO_NO_TELEMETRY: "1", EXPO_OFFLINE: "1" };
  for (const name of ["APP_ID", "EXPO_PUBLIC_SITE", "LONG_CALLS"]) delete env[name];
  Object.assign(env, more);
  const expo = ["node_modules/expo/bin/cli", "config", "--json", ...type];
  return JSON.parse(execFileSync(process.execPath, expo, { encoding: "utf8", env, maxBuffer: 2 ** 26 }));
}

test("only the shown name follows the product name", () => {
  const made = config();
  assert.equal(made.name, app.name);
  // Phones, both stores and expo.dev know the app by these. A change would make it another app.
  const known = "missucall";
  assert.equal(made.slug, known);
  assert.equal(made.scheme, known);
  assert.equal(made.ios.bundleIdentifier, `app.${known}`);
  assert.equal(made.android.package, `app.${known}`);
});

test("the version is one that the website takes", () => {
  const made = config();
  assert.match(made.version, /^[\d.]{1,20}$/); // as in web/lib/phone-app.ts
  assert.ok(made.android.versionCode >= 5);
});

test("the app shows the main address, and opens links from no other", () => {
  const made = config();
  assert.equal(made.extra.site, app.site);
  const { host } = new URL(app.site);
  assert.deepEqual(made.ios.associatedDomains, [`applinks:${host}`]);
  const data = made.android.intentFilters.flatMap((one: { data: object[] }) => one.data);
  assert.deepEqual(data, [
    { scheme: "https", host, path: "/app" },
    { scheme: "https", host, path: "/connect" },
  ]);
});

test("the website opens the app with the same scheme", () => {
  const screen = readFileSync("../web/app/app/app-screen.tsx", "utf8");
  assert.match(screen, /`\$\{app\.phoneId\}:\/\/pair\?code=/);
});

test("only an app that was built for it asks Android for anything about long calls", () => {
  const manifestOf = (more: Record<string, string>) =>
    JSON.stringify(config(more, ["--type", "introspect"])._internal.modResults.android.manifest);
  const plain = manifestOf({});
  assert.doesNotMatch(plain, /longcalls|READ_PHONE_STATE|NOTIFICATION_LISTENER|SCREENING/);
  const built = manifestOf({ LONG_CALLS: "1" });
  // Every part that the code names, each of them switched off until they want it.
  const code = readFileSync("modules/long-calls/android/src/main/java/app/longcalls/Parts.kt", "utf8");
  const parts = [...code.matchAll(/^class (\w+) : /gm)].map(([, name]) => name);
  assert.equal(parts.length, 5);
  for (const part of parts) assert.ok(built.includes(`"app.longcalls.${part}"`), part);
  const { application } = config({ LONG_CALLS: "1" }, ["--type", "introspect"])._internal.modResults
    .android.manifest.manifest;
  type One = { $: Record<string, string> };
  const ours: One[] = [...application[0].service, ...application[0].receiver].filter((one: One) =>
    one.$["android:name"].startsWith("app.longcalls."),
  );
  for (const { $ } of ours) {
    // What others could reach is off, and Android alone can use it.
    if ($["android:exported"] === "true") assert.equal($["android:enabled"], "false", $["android:name"]);
  }
  // Google Play allows these to hardly any app, and we need none of them.
  assert.doesNotMatch(built, /CALL_LOG|PROCESS_OUTGOING|_SMS|ACCESSIBILITY|EXACT_ALARM|IGNORE_BATTERY/);
});
