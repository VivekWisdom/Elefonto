"use client";

import { type RefObject, useCallback, useLayoutEffect, useRef } from "react";
import type { Pose } from "@/lib/logo-motion";
import { watchScreen } from "@/lib/on-screen";

/** Sets a pose on the drawing itself, so React doesn't render on every frame. */
export function apply(root: Element, pose: Pose) {
  for (const element of root.querySelectorAll<SVGElement>("[data-part]")) {
    const attributes = pose[element.dataset.part as keyof Pose];
    for (const name in attributes) element.setAttribute(name, String(attributes[name]));
  }
}

/** A timer may come late, so this many seconds before something moves there are frames again. */
const EARLY = 0.05;

/**
 * Calls `frame` with the seconds since the start until it returns false. If it returns a number, nothing
 * moves for that many seconds, and it isn't called before they are nearly over. Off the screen it waits,
 * and goes on from the same pose. `rest` draws the end instead for people who asked for less motion, also
 * if they change their mind while it runs. What comes back plays it again from a given second, unless
 * it is still playing or waiting.
 */
export function useLogoMotion(
  root: RefObject<SVGSVGElement | null>,
  frame: (svg: SVGSVGElement, seconds: number) => number | boolean | void,
  rest: (svg: SVGSVGElement) => void,
) {
  const again = useRef<(from: number) => void>(undefined);
  useLayoutEffect(() => {
    const svg = root.current;
    if (!svg) return;
    const less = window.matchMedia("(prefers-reduced-motion: reduce)");
    let next = 0;
    let sleep: ReturnType<typeof setTimeout> | undefined; // only while nothing moves
    let seconds = 0;
    let before: number | undefined; // when the last frame was, unless it starts or waited
    let playing = false; // also while it waits
    let seen = true; // until the browser says otherwise
    const tick = (now: number) => {
      seconds += (now - (before ?? now)) / 1000;
      before = now;
      const still = frame(svg, seconds);
      playing = still !== false;
      if (typeof still === "number" && still > EARLY) sleep = setTimeout(ask, (still - EARLY) * 1000);
      else if (playing) ask();
    };
    const ask = () => {
      sleep = undefined;
      next = requestAnimationFrame(tick);
    };
    const stop = () => {
      cancelAnimationFrame(next);
      clearTimeout(sleep);
      sleep = undefined;
    };
    const play = () => {
      playing = true;
      if (seen) ask();
    };
    const run = () => {
      stop();
      playing = false;
      if (less.matches) return rest(svg);
      frame(svg, 0);
      play();
    };
    run();
    again.current = (from) => {
      if (playing || less.matches) return;
      [seconds, before] = [from, undefined];
      play();
    };
    const unwatch = watchScreen(svg, (on) => {
      if (on === seen) return;
      seen = on;
      // It sleeps since the last frame. That time counts, or the next blink would come late.
      if (sleep !== undefined && before !== undefined) seconds += (performance.now() - before) / 1000;
      stop();
      before = undefined;
      if (playing) play();
    });
    less.addEventListener("change", run);
    return () => {
      stop();
      unwatch();
      less.removeEventListener("change", run);
    };
  }, [root, frame, rest]);
  return useCallback((from: number) => again.current?.(from), []);
}
