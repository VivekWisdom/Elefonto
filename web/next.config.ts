import { execFileSync } from "node:child_process";
import path from "node:path";
import type { NextConfig } from "next";
import app from "../app.config.json" with { type: "json" };
import { GET, ofThisSite, onTestSite, whereGetLeads } from "./lib/get-app.ts";
import { withSound } from "./lib/practice/which-sound.ts";
import { builtFrom } from "./lib/version.ts";

const apiOrigin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

/** Vercel's servers may have no git there. Then the version is the day. */
function commit() {
  if (process.env.VERCEL_GIT_COMMIT_SHA) return process.env.VERCEL_GIT_COMMIT_SHA;
  try {
    return execFileSync("git", ["rev-parse", "HEAD"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    });
  } catch {
    return undefined;
  }
}

const ON_TEST_SITE = onTestSite(process.env.VERCEL_ENV);
const download = ofThisSite(app, ON_TEST_SITE);

const nextConfig: NextConfig = {
  env: {
    ON_TEST_SITE,
    // Shown in Settings, so that someone can say which version they mean.
    WEB_VERSION: builtFrom(commit(), new Date()),
    PRACTICE_SOUNDS: withSound(path.join(__dirname, "public/practice")).join(),
  },
  async rewrites() {
    // Without a space there is nothing to show at these addresses but the landing page. The
    // cookie only picks the page: the API decides what anyone may see. On your own computer you
    // are the owner and need no cookie.
    const noSpace = { missing: [{ type: "cookie" as const, key: "space" }], destination: "/welcome" };
    const landing = process.env.LOCAL_OWNER === "1" ? [] : ["/", "/how-it-works"];
    return {
      beforeFiles: landing.map((source) => ({ source, ...noSpace })),
      afterFiles: [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }],
      fallback: [],
    };
  },
  async redirects() {
    return [
      // The link people share. Never a permanent one: browsers would keep it past the next build.
      { source: GET, destination: whereGetLeads(download.android), permanent: false },
      // The short address of the features and how to test them, and those they had on 30 December 2026.
      ...["/features", "/testing", "/admin/testing"].map((source) => ({
        source,
        destination: "/admin/features",
        permanent: false,
      })),
      // Where the film was until 30 December 2026. Links to it are out there.
      { source: "/how-it-works.mp4", destination: `https://youtu.be/${app.film}`, permanent: false },
      // If Supabase doesn't have our exact return address on its list, it sends people to the front
      // page with the code instead.
      {
        source: "/",
        has: [{ type: "query" as const, key: "code" }],
        destination: "/api/sign-in/back",
        permanent: false,
      },
    ];
  },
  // Its badge would cover a part of the menu. Errors still show.
  devIndicators: false,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    // The repo root, so the app can import ../app.config.json.
    root: path.join(__dirname, ".."),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
