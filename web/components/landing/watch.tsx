"use client";

import { useEffect, useRef, useState } from "react";
import app from "../../../app.config.json";
import { usePage } from "./in-language";

const PLAYER = "https://www.youtube-nocookie.com";
const player = `${PLAYER}/embed/${app.film}?enablejsapi=1&playsinline=1&rel=0&cc_load_policy=1`;
// Browsers let a film begin by itself only without its sound. A tap on the player turns it on.
const BY_ITSELF = "&autoplay=1&mute=1";

/**
 * The film: drawn people, with real screens and real calls of the app. `scripts/video` makes it, and
 * YouTube holds it. Its player loads and begins once half of it is on the screen, as `/privacy` says.
 * For people who asked for less motion it loads and waits.
 */
export function Watch() {
  const { film } = usePage().t;
  const place = useRef<HTMLDivElement>(null);
  const [address, setAddress] = useState("");

  useEffect(() => {
    const box = place.current;
    if (!box) return;
    const watch = new IntersectionObserver(
      (news) => {
        const seen = news.at(-1)!;
        if (seen.intersectionRatio >= 0.5) {
          const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
          setAddress((now) => now || player + (still ? "" : BY_ITSELF));
        } else if (!seen.isIntersecting) {
          const pause = JSON.stringify({ event: "command", func: "pauseVideo", args: [] });
          box.querySelector("iframe")?.contentWindow?.postMessage(pause, PLAYER);
        }
      },
      { threshold: [0, 0.5] },
    );
    watch.observe(box);
    return () => {
      watch.disconnect();
      setAddress(""); // Next keeps this page alive after leaving it, so stop the sound then
    };
  }, []);

  return (
    <div ref={place} className="aspect-video w-full border-4 border-foreground bg-[#1a4a38]">
      {address && (
        <iframe
          src={address}
          title={film.label}
          allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
          referrerPolicy="strict-origin-when-cross-origin"
          className="size-full focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
        />
      )}
      <noscript>
        <a href={`https://youtu.be/${app.film}`} className="text-white underline">
          YouTube
        </a>
      </noscript>
    </div>
  );
}
