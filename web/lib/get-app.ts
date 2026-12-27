/** Sharing the app. One address of our own for every build, so that a link sent today still works. */

export const GET = "/get";

/** Where `/get` leads: to the download, or to the landing page while there is none. */
export function whereGetLeads(android: string) {
  return /^https:\/\/\S+$/.test(android) ? android : "/welcome";
}

/** What people send. Null while there is nothing to download, and then no screen speaks of it. */
export function linkToShare(app: { site: string; android: string }) {
  return whereGetLeads(app.android) === app.android ? `${app.site}${GET}` : null;
}
