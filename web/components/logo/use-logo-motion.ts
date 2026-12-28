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

/**
 * Calls `frame` with the seconds since the start until it returns false. Off the screen it waits, and
 * goes on from the same pose. `rest` draws the end instead for people who asked for less motion, also
 * if they change their mind while it runs. What comes back plays it again from a given second, unless
 * it is still playing or waiting.
 */
export function useLogoMotion(
  root: RefObject<SVGSVGElement | null>,
  frame: (svg: SVGSVGElement, seconds: number) => boolean | void,
  rest: (svg: SVGSVGElement) => void,
) {
  const again = useRef<(from: number) => void>(undefined);
  useLayoutEffect(() => {
    const svg = root.current;
    if (!svg) return;
    const less = window.matchMedia("(prefers-reduced-motion: reduce)");
    let next = 0;
    let seconds = 0;
    let before: number | undefined; // when the last frame was, unless it starts or waited
    let playing = false; // also while it waits
    let seen = true; // until the browser says otherwise
    const tick = (now: number) => {
      seconds += (now - (before ?? now)) / 1000;
      before = now;
      playing = frame(svg, seconds) !== false;
      if (playing) next = requestAnimationFrame(tick);
    };
    const play = () => {
      playing = true;
      if (seen) next = requestAnimationFrame(tick);
    };
    const run = () => {
      cancelAnimationFrame(next);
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
      cancelAnimationFrame(next);
      before = undefined;
      if (playing) play();
    });
    less.addEventListener("change", run);
    return () => {
      cancelAnimationFrame(next);
      unwatch();
      less.removeEventListener("change", run);
    };
  }, [root, frame, rest]);
  return useCallback((from: number) => again.current?.(from), []);
}
