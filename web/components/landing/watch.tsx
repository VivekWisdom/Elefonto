"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import app from "../../../app.config.json";
import { usePage } from "./in-language";

const frame =
  "block w-full border-4 border-foreground focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

/**
 * The film: drawn people, with real screens and real calls of the app. `scripts/video` makes it, and
 * YouTube holds it. Nothing is asked of YouTube before someone presses, as `/privacy` says. Without
 * a script the picture is a plain link to it.
 */
export function Watch() {
  const { film } = usePage().t;
  const [plays, setPlays] = useState(false);

  // Next keeps this page alive after leaving it, so stop the sound then.
  useEffect(() => () => setPlays(false), []);

  if (plays) {
    return (
      <iframe
        src={`https://www.youtube-nocookie.com/embed/${app.film}?autoplay=1&playsinline=1&rel=0`}
        title={film.label}
        allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
        referrerPolicy="strict-origin-when-cross-origin"
        className={`${frame} aspect-video bg-[#1a4a38]`}
      />
    );
  }
  return (
    <a
      href={`https://youtu.be/${app.film}`}
      aria-label={`${film.label}, YouTube`}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey) return; // they want it in a new tab
        event.preventDefault();
        setPlays(true);
      }}
      className={`${frame} bg-[#1a4a38] text-white`}
    >
      <Image src="/how-it-works.jpg" alt="" width={1920} height={1080} unoptimized className="h-auto w-full" />
      <span className="flex min-h-14 items-center justify-center gap-3 border-t-4 border-foreground text-xl font-semibold">
        <svg viewBox="0 0 24 24" className="size-6 fill-[#f2b134]" aria-hidden>
          <path d="M6 3.5v17l14-8.5z" />
        </svg>
        YouTube
      </span>
    </a>
  );
}
