/** The tour: its stops, where the elephant stands at each, and what this browser remembers of it. */

/** The screens it shows, with made-up people (`lib/made-up-people.ts`). */
export type Screen = "today" | "calendar" | "recap" | "person" | "settings";

export type Stop = {
  /** Also the name of its text, in `tour` of `lib/words`. */
  id: string;
  screen: Screen;
  /** What lights up: elements marked with `data-tour`. The first one matters most. */
  lit: readonly string[];
  /** Open the fold it means, to show what is in it. */
  opens?: boolean;
};

/** In this order. For another one, add it here, mark its element, and write its text. */
export const STOPS = [
  { id: "today", screen: "today", lit: ["who"] },
  { id: "call", screen: "today", lit: ["call"] },
  { id: "tell", screen: "today", lit: ["tell"] }, // only where he can be told what to do
  { id: "recap", screen: "recap", lit: ["recap"] },
  { id: "calendar", screen: "calendar", lit: ["add"], opens: true },
  { id: "person", screen: "person", lit: ["yes", "times"] },
  { id: "settings", screen: "settings", lit: ["language", "hours"] },
] as const satisfies readonly Stop[];

export type StopId = (typeof STOPS)[number]["id"];

/** The next stop, or the one before with `by` -1. Null at either end. `gone` weren't on the screen. */
export function stopAfter(at: StopId, by: 1 | -1, gone: readonly StopId[] = []): StopId | null {
  for (let i = STOPS.findIndex(({ id }) => id === at) + by; STOPS[i]; i += by) {
    if (!gone.includes(STOPS[i].id)) return STOPS[i].id;
  }
  return null;
}

/** Where to go from a stop that has nothing to point at: on in the same direction, or else back. */
export function insteadOf(at: StopId, by: 1 | -1, gone: readonly StopId[]): StopId | null {
  return stopAfter(at, by, gone) ?? (by === -1 ? stopAfter(at, 1, gone) : null);
}

/**
 * The stops of a screen that have nothing on it, once any of the others has: then it has loaded.
 * Null until then.
 */
export function notThere(screen: Screen, seen: (thing: string) => boolean): StopId[] | null {
  const all = STOPS.filter((stop) => stop.screen === screen);
  const missing = all.filter(({ lit }) => !lit.some(seen));
  return missing.length < all.length ? missing.map(({ id }) => id) : null;
}

/* Where things are. All in pixels from the top left of the window. */

export type Box = { left: number; top: number; right: number; bottom: number };
/** The part of the window between the line at the top and the tabs. */
export type View = { top: number; bottom: number };

/** Between what is lit and the elephant's group, and around what is lit. */
export const GAP = 20;
export const ROUND = 8;

const around = (boxes: Box[]) => ({
  top: Math.min(...boxes.map((box) => box.top)) - ROUND,
  bottom: Math.max(...boxes.map((box) => box.bottom)) + ROUND,
});

/** As many as fit beside the group of this height, and always the first. */
export function thatFit(boxes: Box[], view: View, group: number): Box[] {
  const room = view.bottom - view.top - group - GAP;
  const fits = (some: Box[]) => around(some).bottom - around(some).top <= room;
  let some = boxes;
  while (some.length > 1 && !fits(some)) some = some.slice(0, -1);
  return some;
}

/**
 * Where the group goes: under what is lit, or above it. Something too tall for both is lit only as
 * far as the group, so the bubble never covers what it means.
 */
export function place(boxes: Box[], view: View, group: number): { top: number; lit: Box[] } {
  const { top, bottom } = around(boxes);
  const cut = (from: number, to: number) =>
    boxes
      .map((box) => ({
        left: box.left - ROUND,
        right: box.right + ROUND,
        top: Math.max(box.top - ROUND, from),
        bottom: Math.min(box.bottom + ROUND, to),
      }))
      .filter((box) => box.bottom > box.top);
  if (top >= view.top && bottom + GAP + group <= view.bottom) {
    return { top: bottom + GAP, lit: cut(view.top, view.bottom) };
  }
  if (bottom <= view.bottom && top - GAP - group >= view.top) {
    return { top: top - GAP - group, lit: cut(view.top, view.bottom) };
  }
  // Too tall. What it begins with matters most, so the group stands at the bottom.
  const at = view.bottom - group;
  return { top: at, lit: cut(view.top, at - GAP) };
}

/** How far to scroll first. Nothing if the whole thing and the group already fit. */
export function scrollBy(boxes: Box[], view: View, group: number) {
  const { top, bottom } = around(boxes);
  const { lit } = place(boxes, view, group);
  const whole = lit.length === boxes.length && around(lit).bottom - ROUND >= bottom && top >= view.top;
  return whole ? 0 : top - view.top;
}

/** The dark layer, as one path with a hole for each box. Fill it with `evenodd`. */
export function dark(width: number, height: number, holes: Box[], corner = 20) {
  const hole = ({ left, top, right, bottom }: Box) => {
    const r = Math.min(corner, (right - left) / 2, (bottom - top) / 2);
    return `M${left + r} ${top}H${right - r}a${r} ${r} 0 0 1 ${r} ${r}V${bottom - r}a${r} ${r} 0 0 1 ${-r} ${r}H${left + r}a${r} ${r} 0 0 1 ${-r} ${-r}V${top + r}a${r} ${r} 0 0 1 ${r} ${-r}Z`;
  };
  return `M0 0H${width}V${height}H0Z${holes.map(hole).join("")}`;
}

/* What really goes on outside the tour. */

type Today = { suggestion: { reason: string } | null };

/** Someone rings the user, or may need help. Then the tour ends, and Today shows it. */
export function someoneNeedsThem(
  ring: { call: object | null } | null,
  today: Today | null,
  calls: { urgent: boolean }[] | null,
) {
  return Boolean(
    ring?.call || today?.suggestion?.reason === "emergency" || calls?.some((call) => call.urgent),
  );
}

/* What this browser remembers. It may keep nothing for this site: then nothing is ever asked. */

const AT = "tour-at"; // the stop they were at when they left
const ASKED = "tour-asked"; // Today has offered it, or they took it by themselves
const ASKING = "tour-asking"; // for this visit: the offer waits for an answer

function kept(key: string, where: () => Storage) {
  try {
    return where().getItem(key);
  } catch {
    return null;
  }
}

function keep(key: string, value: string | null, where: () => Storage) {
  try {
    if (value === null) where().removeItem(key);
    else where().setItem(key, value);
  } catch {}
}

const always = () => localStorage;
const thisVisit = () => sessionStorage;

/** Where to go on from, or null to begin at the beginning. A stop that is gone counts for nothing. */
export function stoppedAt(): StopId | null {
  const id = kept(AT, always);
  return STOPS.slice(1).find((stop) => stop.id === id)?.id ?? null;
}

export function rememberStop(id: StopId | null) {
  keep(AT, id, always);
}

/** Whether Today offers it now: in one visit only, and not again once they have answered. */
export function offersTour() {
  try {
    return localStorage.getItem(ASKED) === null || sessionStorage.getItem(ASKING) !== null;
  } catch {
    return false; // the answer couldn't be kept, and asking each time is worse than never
  }
}

export function offered() {
  keep(ASKED, "1", always);
  keep(ASKING, "1", thisVisit);
}

export function answered() {
  keep(ASKED, "1", always);
  keep(ASKING, null, thisVisit);
}

/* The way back, so that the keyboard goes on where it was. */

let from: string | null = null;
let returning = false;

export function startedFrom(place: string) {
  from = place;
  returning = false;
}

/** Leaving the tour. False if it was opened by its address, so there is no page to go back to. */
export function goesBack() {
  returning = from !== null;
  return returning;
}

/** True once, for the place it was started from. */
export function cameBackTo(place: string) {
  if (!returning || from !== place) return false;
  from = null;
  returning = false;
  return true;
}
