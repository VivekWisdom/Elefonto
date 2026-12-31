/** Sharing the app. One address of our own for every build, so that a link sent today still works. */

export const GET = "/get";

/** Where `/get` leads: to the download, or to the landing page while there is none. */
export function whereGetLeads(android: string) {
  return /^https:\/\/\S+$/.test(android) ? android : "/welcome";
}

/** Vercel calls every site but the live one a preview. "1" or nothing, because it is built into the pages. */
export const onTestSite = (vercel: string | undefined) => (vercel === "preview" ? "1" : "");

/** The address and the app of the site we are on. The test site has an app of its own, which opens only
 * that site, so neither may ever lead to the other's. */
export function ofThisSite(
  app: { site: string; android: string; testSite: string; testAndroid: string },
  test = process.env.ON_TEST_SITE,
) {
  return test ? { site: app.testSite, android: app.testAndroid } : { site: app.site, android: app.android };
}

/** What people send. Null while there is nothing to download, and then no screen speaks of it. */
export function linkToShare(app: { site: string; android: string }) {
  return whereGetLeads(app.android) === app.android ? `${app.site}${GET}` : null;
}
