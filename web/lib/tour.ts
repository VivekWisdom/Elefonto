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
  /** It is in the menu, which is there before the screen has loaded. */
  inMenu?: boolean;
};

/** In this order, and no more than eight. For another one, add it here, mark its element, and write its text. */
export const STOPS = [
  { id: "today", screen: "today", lit: ["who"] },
  { id: "call", screen: "today", lit: ["call"] },
  { id: "tell", screen: "today", lit: ["elephant"], inMenu: true }, // only with `tell_stays`
  { id: "recap", screen: "recap", lit: ["recap"] },
  { id: "write", screen: "recap", lit: ["write"] }, // only where there is a chat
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
 * The stops of a screen that have nothing on it, once any of the others in the page itself has: then
 * it has loaded. Null until then.
 */
export function notThere(screen: Screen, seen: (thing: string) => boolean): StopId[] | null {
  const all: Stop[] = STOPS.filter((stop) => stop.screen === screen);
  const missing = all.filter(({ lit }) => !lit.some(seen));
  const loaded = all.some((stop) => !stop.inMenu && !missing.includes(stop));
  return loaded ? missing.map(({ id }) => id as StopId) : null;
}

/* Where things are. All in pixels from the top left of the window. */

export type Box = { left: number; top: number; right: number; bottom: number };
/**
 * The part of the window between the line at the top and the tabs. With a `width` it is the wide
 * layout: the menu is at the side, and the elephant's group may stand beside what is lit. `size` is
 * how much larger than on a phone the group is (`sizeFor`).
 */
export type View = { top: number; bottom: number; width?: number; size?: number };

/** Between what is lit and the elephant's group, and around what is lit. */
export const GAP = 20;
export const ROUND = 8;
/** How wide the group is in the wide layout, with the room at its sides. On a phone it fills the window. */
export const GROUP = 384;

/** On a large screen the elephant, his bubble and the buttons grow with the window, or they look lost. */
export const sizeFor = (width: number, height: number) =>
  Math.max(1, Math.min(width / 1250, height / 700, 1.6));

const across = ({ size = 1 }: View) => GROUP * size;

const around = (boxes: Box[]) => ({
  left: Math.min(...boxes.map((box) => box.left)) - ROUND,
  right: Math.max(...boxes.map((box) => box.right)) + ROUND,
  top: Math.min(...boxes.map((box) => box.top)) - ROUND,
  bottom: Math.max(...boxes.map((box) => box.bottom)) + ROUND,
});

/** On which side of what is lit the group has room. Null: only under or above it. */
function sideOf(boxes: Box[], view: View): "left" | "right" | null {
  if (!view.width) return null;
  const { left, right } = around(boxes);
  if (right + across(view) <= view.width) return "right";
  return left - across(view) >= 0 ? "left" : null;
}

/** As many as fit together with the group of this height, and always the first. */
export function thatFit(boxes: Box[], view: View, group: number): Box[] {
  const all = view.bottom - view.top;
  const fits = (some: Box[]) =>
    around(some).bottom - around(some).top <= (sideOf(some, view) ? all : all - group - GAP);
  let some = boxes;
  while (some.length > 1 && !fits(some)) some = some.slice(0, -1);
  return some;
}

type Place = { top: number; left: number; side: "left" | "right" | null; lit: Box[] };

/**
 * Where the group goes: beside what is lit if the window is wide enough, or else under it or above
 * it. Something too tall for both is lit only as far as the group, so the bubble never covers what
 * it means.
 */
export function place(boxes: Box[], view: View, group: number): Place {
  const { top, bottom, left: from, right: to } = around(boxes);
  const side = sideOf(boxes, view);
  const cut = (from: number, to: number) =>
    boxes
      .map((box) => ({
        left: box.left - ROUND,
        right: box.right + ROUND,
        top: Math.max(box.top - ROUND, from),
        bottom: Math.min(box.bottom + ROUND, to),
      }))
      .filter((box) => box.bottom > box.top);
  if (side) {
    return {
      top: Math.max(view.top, Math.min(top, view.bottom - group)),
      left: side === "right" ? to : from - across(view),
      side,
      lit: cut(view.top, view.bottom),
    };
  }
  // In the middle of it, but never over the edge of the window.
  const room = (view.width ?? 0) - across(view);
  const left = view.width ? Math.max(0, Math.min((from + to - across(view)) / 2, room)) : 0;
  if (top >= view.top && bottom + GAP + group <= view.bottom) {
    return { top: bottom + GAP, left, side, lit: cut(view.top, view.bottom) };
  }
  if (bottom <= view.bottom && top - GAP - group >= view.top) {
    return { top: top - GAP - group, left, side, lit: cut(view.top, view.bottom) };
  }
  // Too tall. What it begins with matters most, so the group stands at the bottom.
  const at = view.bottom - group;
  return { top: at, left, side, lit: cut(view.top, at - GAP) };
}

/**
 * How far to scroll first. Nothing if the whole thing and the group already fit, and no more than they
 * need, so that what stands above the thing stays in view.
 */
export function scrollBy(boxes: Box[], view: View, group: number) {
  const { top, bottom } = around(boxes);
  const { lit, side } = place(boxes, view, group);
  const whole = lit.length === boxes.length && around(lit).bottom - ROUND >= bottom && top >= view.top;
  if (whole) return 0;
  const end = bottom + (side ? 0 : GAP + group);
  return Math.min(top - view.top, Math.max(0, end - view.bottom) || Infinity);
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

/** After opening a space or signing in: whoever comes in now is asked, whoever was here before. */
export function askAgain() {
  keep(ASKED, null, always);
  keep(ASKING, null, thisVisit);
  keep(AT, null, always);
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
