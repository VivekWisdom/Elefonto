/**
 * An account that the owner of the app deactivated. One page stands in the place of all others
 * (`components/deactivated.tsx`), so a new one is closed by itself. What the server refuses is in
 * `core/deactivated.py`.
 */

/** Said in the page when the server refused something because of that. */
export const REFUSED = "deactivated";

/** Somebody may need help there, a talk goes on, or another name can sign in. */
const OPEN = new Set(["/help", "/long-call", "/join", "/judges"]);
/** The screen must not go while they talk. */
const TALKS = new Set(["/ring", "/talk", "/phone", "/join", "/help"]);

/** `/talk` rings someone with a person in its address. Without one it is a call that is there already. */
export const staysOpen = (path: string, search: string) =>
  OPEN.has(path) || (path === "/talk" && !new URLSearchParams(search).has("person"));

export const mayBeTalking = (path: string) => TALKS.has(path);
