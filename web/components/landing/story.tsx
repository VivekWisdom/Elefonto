"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { apply, draw, HELLO, SCENES, showing, TOGETHER } from "@/lib/story-motion";
import { Petals } from "../petals";
import { usePage } from "./in-language";
import { StoryPicture } from "./story-picture";

const LESS = "(prefers-reduced-motion: reduce)";
const watchMotion = (changed: () => void) => {
  const less = matchMedia(LESS);
  less.addEventListener("change", changed);
  return () => less.removeEventListener("change", changed);
};

const title = "text-xl font-semibold md:text-2xl";
const words = "font-display text-[calc(var(--fit,1)*min(2.6rem,11.5vw,5.6svh))] leading-[1.05] [&:not(:lang(en))]:leading-[1.15] font-semibold tracking-tight text-balance md:text-[calc(var(--fit,1)*min(4.5rem,9svh))]";
const sizes =
  "[--floor:2.5rem] [--home:min(47vw,22rem,36svh)] [--out:calc(0.06*var(--home))] md:[--floor:3.5rem] md:[--out:0px]";
/** How far to scroll for each scene, and to stay with the last one, in hundredths of the screen. */
const [EACH, LAST] = [62, 45];

const small = "mt-3 block text-xl leading-snug font-semibold tracking-normal md:mt-5 md:text-3xl md:[&:not(:lang(en))]:text-2xl";

/** A bead for each day, on a string. The ones before today are filled. */
function Days({ today }: { today: number }) {
  const { days } = usePage().t;
  return (
    <ol aria-hidden className="relative mx-auto mt-3 flex w-full max-w-md justify-between max-md:-ml-3 max-md:w-[calc(100%+1.5rem)] md:mt-4">
      <span className="absolute inset-x-3 top-3 -mt-px h-0.5 bg-foreground/50" />
      {days.map((day, at) => (
        <li key={day} className="relative flex w-8 flex-col items-center gap-0.5">
          <span
            className={`size-6 rounded-full border-3 border-foreground transition-transform duration-300 ${at === today ? "scale-125 bg-(--thread)" : at < today ? "bg-foreground" : "bg-(--sky)"}`}
          />
          <span className={`text-base leading-6 ${at === today ? "font-semibold" : ""}`}>{day}</span>
        </li>
      ))}
    </ol>
  );
}

/** The Sunday has the last three scenes. */
const dayOf = (scene: number) => Math.min(6, scene);
/** Which scenes have a second, smaller line. */
const more = (scene: number, { rohan, alone }: { rohan: string; alone: string }) =>
  scene === HELLO ? rohan : scene === TOGETHER ? alone : undefined;

/** Follows the page: scrolling through the week turns its days, and the picture stays where it is. */
function Moving() {
  const { days, week } = usePage().t;
  const track = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [scene, setScene] = useState(0);

  useEffect(() => {
    const [way, root] = [track.current, stage.current];
    if (!way || !root) return;
    let next = 0;
    let shown = 0;
    const goal = () => {
      const { top, height } = way.getBoundingClientRect();
      const each = (height - root.offsetHeight) / (SCENES - 1 + LAST / EACH);
      return Math.min(SCENES - 1, Math.max(0, -top / each));
    };
    const step = () => {
      const to = goal();
      // Glides after the page, because the wheel of a mouse moves it in jumps.
      shown = Math.abs(to - shown) < 0.002 ? to : shown + (to - shown) * 0.16;
      apply(root, draw(shown));
      root.querySelectorAll<HTMLElement>("[data-scene]").forEach((line, at) => {
        line.style.opacity = String(showing(at, shown));
      });
      setScene(Math.round(shown));
      next = shown === to ? 0 : requestAnimationFrame(step);
    };
    const start = () => {
      next ||= requestAnimationFrame(step);
    };
    start();
    window.addEventListener("scroll", start, { passive: true });
    window.addEventListener("resize", start);
    return () => {
      cancelAnimationFrame(next);
      window.removeEventListener("scroll", start);
      window.removeEventListener("resize", start);
    };
  }, []);

  return (
    <div ref={track} className="story-track" style={{ height: `${100 + (SCENES - 1) * EACH + LAST}svh` }}>
      <div
        ref={stage}
        data-part="stage"
        style={draw(0).stage.style as React.CSSProperties}
        className={`story story-moving ${sizes} sticky top-0 h-svh overflow-clip text-foreground`}
      >
        <StoryPicture p={0} hello={week.hello} news={week.news} />
        {scene === TOGETHER && <Petals className="absolute inset-0" third="#d9573f" />}
        <div className="story-words relative px-6 pt-5 text-center md:pt-8">
          <h2 className={title}>{week.title}</h2>
          <Days today={dayOf(scene)} />
          <ol className="relative mx-auto mt-6 max-w-80 md:mt-10 md:max-w-xl">
            {week.lines.map((text, at) => (
              <li
                key={at} // the same line in another language: `step` has set how it shows
                data-scene={at}
                style={{ opacity: at ? 0 : 1 }}
                className={`${words} ${at ? "absolute inset-x-0 top-0" : ""}`}
              >
                <span className="sr-only">{days[dayOf(at)]}: </span>
                {text}
                {more(at, week) && <span className={small}>{more(at, week)}</span>}
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

/** For less motion, and for a browser without JavaScript: the same week as pictures that stand still. */
function Still() {
  const { days, week } = usePage().t;
  return (
    <div className="mx-auto max-w-6xl px-6 py-16 md:px-12">
      <h2 className="text-center text-4xl font-semibold tracking-tight text-balance md:text-5xl [&:is(:lang(ta),:lang(ml))]:max-md:text-3xl">{week.title}</h2>
      <ol className="mt-8 grid gap-6 md:grid-cols-3">
        {week.lines.map((text, at) => (
          <li
            key={at}
            style={draw(at).stage.style as React.CSSProperties}
            className="story relative h-120 overflow-clip rounded-3xl p-5 text-center text-foreground [--floor:1.5rem] [--home:9.5rem] [--out:0.6rem]"
          >
            <StoryPicture p={at} small hello={week.hello} news={week.news} />
            <p className="relative text-lg font-semibold">{days[dayOf(at)]}</p>
            <p className="relative font-display text-3xl leading-tight font-semibold text-balance">{text}</p>
            {more(at, week) && <p className="relative mt-2 text-lg font-semibold">{more(at, week)}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}

/** A family's week in which the call never happens, until it does. The largest part of the page. */
export function Story() {
  const less = useSyncExternalStore(watchMotion, () => matchMedia(LESS).matches, () => false);
  return (
    <section>
      {less ? <Still /> : <Moving />}
      <noscript>
        <style>{".story-track{display:none}"}</style>
        <Still />
      </noscript>
    </section>
  );
}
