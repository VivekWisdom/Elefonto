import type { Person } from "./people.ts";

/**
 * Anyone who needs the user first (they may have asked us to stop, or haven't agreed yet), then
 * those not talked to for longest. No talk noted counts as longest. Then those who said stop, and
 * the practice person last.
 */
export function inOrder(people: Person[]) {
  const group = (one: Person) =>
    one.is_practice ? 3 : one.stopped ? 2 : one.may_have_stopped || (!one.consent_at && !one.is_sample) ? 0 : 1;
  const days = (one: Person) => one.days_since ?? Number.MAX_SAFE_INTEGER;
  return [...people].sort((a, b) => group(a) - group(b) || days(b) - days(a));
}

/**
 * The practice person is there to try a call with until there is someone real to call: one who has
 * said yes, and hasn't asked us to stop. Without one they are back by themselves, with their earlier
 * calls. `who_may_be_meant` in `core/tell.py` does the same for the elephant.
 */
export function onScreen(people: Person[]) {
  const hasReal = people.some(
    (one) => !one.is_practice && one.consent_at && !one.stopped && !one.may_have_stopped,
  );
  return hasReal ? people.filter((one) => !one.is_practice) : people;
}
