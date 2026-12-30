/**
 * The pages that are open to everyone, by their folder in `app`. Only these are counted. Never add one
 * that a private link opens (`call`, `message`, `connect`, `family`), one for an emergency (`help`), or
 * one inside someone's space (`(app)`, `ring`, `phone`, `join`, `talk`, `setup`): that somebody was there is theirs.
 */
export const COUNTED = ["welcome", "how-it-works", "try", "tour", "guide", "open", "privacy", "terms"];

/** Whether the page in this folder is counted. "/" is the landing page for some and Today for others, so
 * the address alone can't tell. */
export function isCounted(folder: string | null) {
  return folder !== null && COUNTED.includes(folder);
}

/**
 * What Vercel gets of a visit: the address without what follows `?` or `#`, where our codes stand. Null
 * sends nothing.
 */
export function withoutCodes<Visit extends { url: string }>(visit: Visit): Visit | null {
  const { origin, pathname } = new URL(visit.url);
  const folder = pathname.split("/")[1] || "welcome"; // "/" is sent only from the landing page
  return isCounted(folder) ? { ...visit, url: origin + pathname } : null;
}
