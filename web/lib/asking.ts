import type { CallStatus } from "./call";

/** LiveKit's free plan answers 1,000 questions a minute, from all open pages together. */
const SOON = 1000;
const SLOWER = 2000;
const NOBODY_YET = 3000;

/** How long the page of a call waits before it asks again, in milliseconds. Every second only while
 * something may come that the user has to act on. Answering takes the AI about six seconds before it
 * can ask them to join, so a slower page notices in time. */
export function askAgainAfter(state: CallStatus["state"]): number {
  if (state === "waiting") return NOBODY_YET;
  if (state === "companion" || state === "wrap_up" || state === "ended") return SLOWER;
  return SOON;
}
