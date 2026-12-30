import type { Person } from "./people.ts";
import { clockIn, dateIn, dayIn, ownZone, sameClock, slotIn } from "./times.ts";
import type { Words } from "./words";

/** Why the app asks before calling outside the times that suit them. */
export function notNow({ timezone: zone, availability, next_good }: Person, words: Words) {
  const t = words.ring;
  const today = dateIn(zone);
  const clock = clockIn(zone, undefined, words);
  const now = availability.away.some(({ from, to }) => from <= today && today <= to)
    ? t.awayToday
    : sameClock(zone)
      ? t.notNow(clock)
      : t.notNowThere(clock);
  if (!next_good) return now;
  const start = new Date(next_good.start);
  const mine = ownZone();
  const [theirs, yours] = [dayIn(zone, start, words), dayIn(mine, start, words)];
  const next = t.nextGood(theirs, slotIn(zone, next_good, words));
  if (sameClock(zone, start)) return `${now} ${next}`;
  const times = slotIn(mine, next_good, words);
  return `${now} ${next} ${yours === theirs ? t.nextGoodForYou(times) : t.nextGoodDayForYou(yours, times)}`;
}
