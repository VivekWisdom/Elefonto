"use client";

import { useEffect, useRef, useState } from "react";
import app from "../../../app.config.json";
import { htmlLang, type Language } from "@/lib/languages";
import { primary } from "@/lib/ui";
import { Petals } from "../petals";
import { Both } from "./both";
import { EXAMPLES } from "./examples";
import { Held } from "./string-phone";
import { SOUNDS } from "./words";

const focus =
  "focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";
const main = `min-h-14 rounded-full bg-foreground px-8 text-2xl font-semibold text-background ${focus}`;
const other = `min-h-14 rounded-full border-2 border-foreground/50 px-8 text-2xl font-semibold ${focus}`;
const title = "text-3xl leading-tight font-semibold tracking-tight text-balance focus:outline-none md:text-4xl";

type Scene = "sent" | "answered" | "joined" | "busy";

/** A pretend call to press through. Its only sound is the example opening, when they answer, in Hindi or English. */
export function TryACall({ theirs }: { theirs: Language }) {
  const [hers, yours] = [EXAMPLES[theirs], EXAMPLES.en];
  const sound = SOUNDS[theirs];
  const starts = (sound ?? SOUNDS.hi!).starts; // in the other languages the lines come at half of these
  const audio = useRef<HTMLAudioElement>(null);
  const result = useRef<HTMLElement>(null);
  const drawing = useRef<HTMLDivElement>(null);
  const moved = useRef(false); // not before the first press, or the page would jump here by itself
  const [scene, setScene] = useState<Scene>("sent");
  const [playing, setPlaying] = useState(false);
  const [line, setLine] = useState(0);
  const [silent, setSilent] = useState(false);

  // Next keeps this page alive after leaving it, so stop the sound then.
  useEffect(() => {
    const player = audio.current;
    return () => player?.pause();
  }, []);

  // The button that was pressed is gone, so whoever uses a keyboard goes on from the new heading.
  useEffect(() => {
    if (!moved.current) return;
    result.current?.focus({ preventScroll: true });
    // The string is what changes, and on a phone the buttons are a long way below it.
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    drawing.current?.scrollIntoView({ behavior: still ? "auto" : "smooth" });
  }, [scene]);

  function answer() {
    moved.current = true;
    setScene("answered");
    setSilent(false);
    setLine(0);
    const player = audio.current;
    if (!player || !sound) return;
    player.currentTime = 0;
    player.play().catch((error) => setSilent(error.name !== "AbortError"));
  }

  function choose(next: Scene) {
    audio.current?.pause();
    setScene(next);
  }

  return (
    <section
      className="stage on-green relative flex flex-col overflow-clip rounded-[2rem] pt-8 pb-8 md:pt-10 md:pb-10"
      data-scene={scene}
      data-playing={playing}
    >
      <audio
        ref={audio}
        src={sound?.file}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(event) => {
          const now = event.currentTarget.currentTime;
          setLine(starts.findLastIndex((start) => now >= start));
        }}
      />
      <header className="px-6 text-center">
        <h3 className="text-3xl leading-tight font-semibold tracking-tight md:text-4xl">Try a pretend call</h3>
        <p className="mt-2 text-lg opacity-85">
          {sound ? "Made-up people, and a stock AI voice." : "Made-up people. The sound is only in Hindi and English."}
        </p>
      </header>
      <div ref={drawing} className="relative mt-5 scroll-mt-4 px-6 md:px-10">
        <div className="mb-1 flex justify-between text-lg">
          <span>You</span>
          <span>Mammi</span>
        </div>
        <Held
          size="[--cup:3.5rem] [--hang:7rem] [--elephant:6rem] md:[--cup:4.5rem] md:[--hang:8.5rem] md:[--elephant:7rem]"
          you="text-foreground"
          them="text-[#e0ab74]"
        />
      </div>
      {scene === "joined" && <Petals className="absolute inset-x-0 top-40 bottom-0" third="#fdf8f1" />}

      <div className="flex min-h-96 flex-1 flex-col items-center justify-center gap-4 px-5 pt-4 text-center md:px-10">
        {scene === "sent" && (
          <>
            <p ref={(p) => void (result.current = p)} tabIndex={-1} className="text-xl text-balance focus:outline-none">
              You’re Rohan. You sent Mammi a link. She sees:
            </p>
            <div className="on-paper flex w-full max-w-sm flex-col gap-4 rounded-3xl p-5">
              <p>
                <Both first={[theirs, hers.ready]} second={["en", yours.ready]} />
              </p>
              <p>
                <Both first={[theirs, hers.aiWillTalk]} second={["en", yours.aiWillTalk]} size="text-xl" />
              </p>
              <button type="button" onClick={answer} className={`${primary} flex-col`}>
                <span lang={htmlLang(theirs)} className="leading-tight">
                  {hers.talk}
                </span>
                {theirs !== "en" && (
                  <span lang="en" className="text-lg leading-tight font-normal">
                    {yours.talk}
                  </span>
                )}
              </button>
            </div>
            <p className="text-lg opacity-85">{sound ? "With sound. " : ""}Nobody is really called.</p>
          </>
        )}

        {scene === "answered" && (
          <>
            <h4 ref={(h) => void (result.current = h)} tabIndex={-1} className="sr-only">
              Mammi hears
            </h4>
            <div className="flex flex-col gap-2 md:gap-3">
              {hers.opening.map((said, at) => (
                <p
                  key={said}
                  style={sound ? undefined : { animationDelay: `${starts[at] / 2}s` }}
                  className={`transition-opacity ${sound ? "" : "pop"} ${playing && at !== line ? "opacity-60" : ""}`}
                >
                  <Both first={[theirs, said]} second={["en", yours.opening[at]]} />
                </p>
              ))}
            </div>
            {silent && <p role="alert">The sound didn’t play, but these are the words.</p>}
            <p className="text-2xl font-semibold text-balance">Mammi is free. Are you?</p>
            <div className="flex flex-wrap justify-center gap-4">
              <button type="button" onClick={() => choose("joined")} className={main}>
                Yes!
              </button>
              <button type="button" onClick={() => choose("busy")} className={other}>
                Not now
              </button>
            </div>
          </>
        )}

        {scene === "joined" && (
          <>
            <h4 ref={(h) => void (result.current = h)} tabIndex={-1} className={title}>
              It’s just the two of you.
            </h4>
            <p className="on-paper rounded-3xl px-5 py-3">
              <Both first={[theirs, hers.handover]} second={["en", yours.handover]} />
            </p>
            <p className="text-xl text-balance">The AI says this, then leaves.</p>
          </>
        )}

        {scene === "busy" && (
          <>
            <h4 ref={(h) => void (result.current = h)} tabIndex={-1} className={title}>
              {app.name} keeps Mammi company.
            </h4>
            <p className="text-xl text-balance">It chats, as an AI and never as you. Then you get a recap:</p>
            <dl className="drop-in on-paper w-full max-w-xl -rotate-1 rounded-3xl p-5 text-left md:p-7">
              {(
                [
                  ["A message for you", "message"],
                  ["What they shared", "shared"],
                  ["Next time", "next"],
                ] as const
              ).map(([name, key], at) => (
                <div key={key} className={at ? "mt-3" : ""}>
                  <dt className="text-base text-muted">{name}</dt>
                  <dd>
                    <Both first={[theirs, hers[key]]} second={["en", yours[key]]} size={at ? "text-xl" : "text-2xl"} />
                  </dd>
                </div>
              ))}
            </dl>
          </>
        )}

        {(scene === "joined" || scene === "busy") && (
          <div className="flex flex-wrap justify-center gap-4">
            <button type="button" onClick={() => choose(scene === "joined" ? "busy" : "joined")} className={main}>
              {scene === "joined" ? "And if you’re busy?" : "And if you’re free?"}
            </button>
            <button type="button" onClick={() => choose("sent")} className={other}>
              Start again
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
