"use client";

import { useEffect, useRef } from "react";
import { usePage } from "./in-language";

/**
 * The film: drawn people, with real screens and real calls of the app. `scripts/video` makes it.
 * Nothing loads until it is played, and its captions hold what the narrator says: the words of the
 * calls are in the picture.
 */
export function Watch() {
  const { film } = usePage().t;
  const video = useRef<HTMLVideoElement>(null);

  // Next keeps this page alive after leaving it, so stop the sound then.
  useEffect(() => {
    const film = video.current;
    return () => film?.pause();
  }, []);

  return (
    <video
      ref={video}
      controls
      playsInline
      preload="none"
      poster="/how-it-works.jpg"
      width={1920}
      height={1080}
      aria-label={film.label}
      className="h-auto w-full border-4 border-foreground bg-background focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
    >
      <source src="/how-it-works.mp4" type="video/mp4" />
      <track kind="captions" src="/how-it-works.vtt" srcLang="en" label="English" />
    </video>
  );
}
