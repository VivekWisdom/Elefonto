/**
 * How the week on the landing page moves as someone scrolls through it. Like the logo: plain numbers
 * in, and attributes and styles out. `p` is where they are: 0 is Monday, and 1 is Tuesday.
 */

import { smooth } from "./logo-motion.ts";

/** Six evenings, and then three moments of the Sunday. */
export const LINK = 6;
export const HELLO = 7;
export const TOGETHER = 8;
export const SCENES = 9;
/** How far around its middle a scene stands still. The rest of the way it turns into the next. */
const HOLDS = 0.28;

const { max, min, sin, PI } = Math;
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
const round = (x: number) => Math.round(x * 100) / 100;

/** Which two scenes `p` lies between, and how far it has gone from one to the other. */
function between(p: number): [from: number, to: number, how: number] {
  const now = min(SCENES - 1, max(0, p));
  const from = min(SCENES - 2, Math.floor(now));
  return [from, from + 1, smooth((now - from - HOLDS) / (1 - 2 * HOLDS))];
}

/**
 * How far they have scrolled: `top` and `height` are of the whole way, `screen` is the height of the
 * picture that stands still, and `last` how long the last scene stays, next to one of the others.
 * Null when it can't be seen, as after a press that leads to another page: then nothing has a height.
 */
export function placeIn({ top, height }: { top: number; height: number }, screen: number, last: number) {
  if (!screen || height <= screen) return null;
  return min(SCENES - 1, max(0, -top / ((height - screen) / (SCENES - 1 + last))));
}

/** A value that is given for each scene, on its way from one to the next. */
export function at(values: readonly number[], p: number) {
  const [from, to, how] = between(p);
  return mix(values[from], values[to], how);
}

function blend(a: string, b: string, k: number) {
  const part = (hex: string, from: number) => parseInt(hex.slice(from, from + 2), 16);
  const both = [1, 3, 5].map((from) => Math.round(mix(part(a, from), part(b, from), k)));
  return `#${both.map((x) => x.toString(16).padStart(2, "0")).join("")}`;
}

/** How bright a colour is to the eye, from 0 to 1, as in WCAG. */
function light(hex: string) {
  const [r, g, b] = [1, 3, 5].map((from) => {
    const c = parseInt(hex.slice(from, from + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Dark or light writing, whichever is easier to read. Never a mix, which nobody could read. */
function ink(sky: string) {
  const [dark, cream] = ["#2b211b", "#fdf8f1"];
  return (light(sky) + 0.05) ** 2 > (light(dark) + 0.05) * (light(cream) + 0.05) ? dark : cream;
}

function colour(values: readonly string[], p: number) {
  const [from, to, how] = between(p);
  return blend(values[from], values[to], how);
}

/** One row for each thing that changes, and one value in it for each scene. */
//                Mon        Tue        Wed        Thu        Fri        Sat        Sun: link  hello     together
const SKY = ["#ee9a4d", "#174b3a", "#0f2b23", "#4c625c", "#8f3a28", "#f2b134", "#f9dd9a", "#f9dd9a", "#fbe3a4"];
const HORIZON = ["#f7cf86", "#2f7a5e", "#1b4a3b", "#8fa39b", "#ec9a50", "#fbe3a4", "#fdf8f1", "#fdf8f1", "#fdf8f1"];
const NIGHT = [0.15, 0.7, 1, 0.4, 0.45, 0, 0, 0, 0];
const SUN = [44, 105, 105, 105, 62, 46, 40, 39, 38]; // how far down, in hundredths
const MOON = [105, 40, 34, 34, 34, 34, 34, 34, 34];
const MOONLIGHT = [1, 1, 1, 0, 0, 0, 0, 0, 0]; // the rain clouds cover it, so it never crosses the writing
const RAIN = [0, 0, 0, 1, 0, 0, 0, 0, 0];
const YOUR_LIGHT = [1, 1, 1, 1, 1, 1, 1, 1, 1];
const HER_LIGHT = [1, 1, 0, 1, 1, 1, 1, 1, 1];
/** The marigolds on her balcony, and whether they are open yet. */
const STEM = [0.3, 0.42, 0.54, 0.68, 0.84, 1, 1, 1, 1];
const BLOOM = [0.12, 0.18, 0.24, 0.32, 0.45, 1, 1, 1, 1];
/** Where the two are at their windows, how they hold their heads, and what is beside them. */
const YOU_X = [0, -6, 4, -6, -10, 0, 0, 2, 8];
const YOU_DOWN = [0, 2, 0, 2, 0, 12, 0, 0, -4];
const YOU_TILT = [8, 10, 0, 14, 4, 22, 8, 0, -6];
const YOU_SMILE = [0.4, -0.4, 0, -0.2, -0.3, -0.6, 0.6, 0.7, 1];
const LAPTOP = [0, 1, 0, 1, 0, 0, 0, 0, 0];
const BAGS = [0, 0, 0, 0, 1, 0, 0, 0, 0];
const YOUR_PHONE = [1, 0, 0, 0, 0, 0, 1, 0, 0];
const HER_X = [6, 2, 0, 4, 2, 10, 0, -6, -8];
const HER_TILT = [0, -8, 0, 0, -6, 10, -8, -2, 5];
const HER_SMILE = [0.4, 0.1, 0, 0.1, 0, 0.5, 0.6, 0.7, 1];
const TEA = [1, 0, 0, 1, 0, 0, 0, 0, 0];
const HER_PHONE = [0, 1, 0, 0, 1, 0, 1, 0, 0];
/** The elephant: 0 while he is behind the wall, and 1 once he holds the string up. */
export const LIFT = [0, 0, 0, 0, 0, 0, 0, 1, 1];
/** The string: 1 is slack, and nearly 0 is tight. He leaves as it tightens (see `--drop` in globals.css). */
export const DROP = [1, 1, 1, 1, 1, 1, 1, 1, 0.01];

type Point = [x: number, y: number];
/** The string between the cups, once it hangs by itself and once he holds it up in the middle. */
const HANGS: Point[] = [[0, 0], [6, 66], [26, 96], [50, 96], [74, 96], [94, 66], [100, 0]];
const HELD: Point[] = [[0, 0], [3, 70], [24, 122], [50, 78], [76, 122], [97, 70], [100, 0]];
/** From his grip to where it is when he is behind the wall, in hundredths of the hanging string. */
export const RISE = 75.5;

/** Nothing moves the string until his grip has come up to it. */
export function string(lift: number) {
  const grip = HELD[3][1] + RISE * (1 - lift);
  const k = max(0, (HANGS[3][1] - grip) / (HANGS[3][1] - HELD[3][1]));
  const [from, a, b, middle, c, d, to] = HANGS.map(([x, y], i) => [mix(x, HELD[i][0], k), mix(y, HELD[i][1], k)].map(round).join(" "));
  return `M${from}C${a} ${b} ${middle}C${c} ${d} ${to}`;
}

/** Words stay longer than the picture stands still, and change quickly halfway. */
const READS = 0.42;

/** How clearly a scene's words show: never two at once. */
export function showing(scene: number, p: number) {
  return round(1 - smooth((Math.abs(min(SCENES - 1, max(0, p)) - scene) - READS) / (0.5 - READS)));
}

const mouth = (smile: number) => `M-5 ${round(-1.5 * smile)}Q0 ${round(5 * smile)} 5 ${round(-1.5 * smile)}`;

export type Part = { set?: Record<string, string | number>; style?: Record<string, string | number> };

/** Every part of the picture that changes. */
export function draw(p: number) {
  const night = at(NIGHT, p);
  const link = min(1, max(0, (p - LINK + 0.45) / 0.6)); // on its way from your window to hers
  const see = (values: readonly number[]): Part => ({ set: { opacity: round(at(values, p)) } });
  const shift = (values: readonly number[], down = 0): Part => ({ set: { transform: `translate(${round(at(values, p))} ${round(down)})` } });
  return {
    stage: {
      style: {
        "--sky": colour(SKY, p),
        "--horizon": colour(HORIZON, p),
        "--foreground": ink(colour(SKY, p)),
        // As on every green ground, the string swaps its colours in the dark, or it wouldn't show.
        "--thread": blend("#b8321f", "#f2b134", min(1, night * 1.6)),
        "--twist": blend("#f2b134", "#b8321f", min(1, night * 1.6)),
        "--drop": round(at(DROP, p)),
      },
    },
    sun: { style: { top: `${round(at(SUN, p))}%` } },
    moon: { style: { top: `${round(at(MOON, p))}%`, opacity: round(at(MOONLIGHT, p)) } },
    stars: { style: { opacity: round(smooth((night - 0.45) / 0.5)) } },
    rain: { style: { opacity: round(at(RAIN, p)) } },
    dusk1: { set: { opacity: round(0.62 * night) } },
    dusk2: { set: { opacity: round(0.62 * night) } },
    lamps: { set: { opacity: round(min(1, night * 1.8)) } },
    yourDark: { set: { opacity: round(0.85 * (1 - at(YOUR_LIGHT, p))) } },
    herDark: { set: { opacity: round(0.85 * (1 - at(HER_LIGHT, p))) } },
    you: shift(YOU_X, at(YOU_DOWN, p)),
    yourHead: { set: { transform: `rotate(${round(at(YOU_TILT, p))})` } },
    yourMouth: { set: { d: mouth(at(YOU_SMILE, p)) } },
    laptop: see(LAPTOP),
    bags: see(BAGS),
    yourPhone: see(YOUR_PHONE),
    her: shift(HER_X, p > HELLO ? -3 * sin(PI * 3 * min(1, p - HELLO)) ** 2 : 0),
    herHead: { set: { transform: `rotate(${round(at(HER_TILT, p))})` } },
    herMouth: { set: { d: mouth(at(HER_SMILE, p)) } },
    tea: see(TEA),
    herPhone: see(HER_PHONE),
    stem: { set: { transform: `translate(0 ${round(34 * (1 - at(STEM, p)))})` } },
    bloom1: { set: { transform: `scale(${round(at(BLOOM, p))})` } },
    bloom2: { set: { transform: `scale(${round(at(BLOOM, p) * 0.86)})` } },
    bloom3: { set: { transform: `scale(${round(at(BLOOM, p) * 0.78)})` } },
    string1: { set: { d: string(at(LIFT, p)) } },
    string2: { set: { d: string(at(LIFT, p)) } },
    elephant: { style: { transform: `translateY(${round(105 * (1 - at(LIFT, p)))}%)` } },
    link: {
      style: {
        left: `${round(100 * link)}%`,
        top: `${round(-46 * sin(PI * link))}%`,
        opacity: round(smooth(link / 0.12) * (1 - smooth((link - 0.88) / 0.12))),
      },
    },
    hello: { style: { opacity: showing(HELLO, p) } },
    news: { style: { opacity: round(smooth((p - TOGETHER + 0.35) / 0.2)) } },
  } satisfies Record<string, Part>;
}

export type Picture = ReturnType<typeof draw>;

/** Puts a picture on the page without React, which would render every frame. */
export function apply(root: HTMLElement, picture: Picture) {
  for (const element of [root, ...root.querySelectorAll<HTMLElement>("[data-part]")]) {
    const part: Part | undefined = picture[element.dataset.part as keyof Picture];
    for (const name in part?.set) element.setAttribute(name, String(part.set[name]));
    for (const name in part?.style) element.style.setProperty(name, String(part.style[name]));
  }
}
