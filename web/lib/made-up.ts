/**
 * The tour shows the real screens with made-up people in them. While the browser is at `/tour`,
 * `lib/api.ts` asks here and not the server, so nothing there can be read, saved, rung or lost.
 */

export const TOUR = "/tour";

/** What a screen may read, by path. Undefined for anything it has no answer to. */
export type Space = (path: string) => unknown;

let space: Space | null = null;

/** Decided by the address alone, so no page from before the tour or after it can be mixed up. */
export function onTour() {
  return typeof window !== "undefined" && window.location.pathname.replace(/\/$/, "") === TOUR;
}

export function showMadeUp(people: Space) {
  space = people;
}

/** Reading only. Everything else is refused, like a path nobody thought of. */
export function madeUp(path: string, method: string): unknown {
  return method === "GET" ? space?.(path) : undefined;
}
