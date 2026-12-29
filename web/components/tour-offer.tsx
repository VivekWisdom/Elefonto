"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useElephantOpen } from "@/lib/elephant-open";
import { TOUR } from "@/lib/made-up";
import { answered, cameBackTo, offered, offersTour, startedFrom } from "@/lib/tour";
import { primary, secondary } from "@/lib/ui";
import { boxed } from "./columns";
import { useMe, useWords } from "./screens";

/** Starts the tour. Whoever comes back from it goes on here, also with a keyboard. */
export function TourLink({ from, children }: { from: string; children: string }) {
  const link = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    if (cameBackTo(from)) link.current?.focus();
  }, [from]);
  return (
    <Link ref={link} href={TOUR} onClick={() => startedFrom(from)} className={secondary}>
      {children}
    </Link>
  );
}

const TODAY = "today";
const half = `${secondary} min-h-12! w-auto! flex-1 px-4!`;

/**
 * After each sign-in Today asks once whether to show the app around. Where the elephant has his button,
 * he hops and asks it himself, in a bubble above him. Pressing him is an answer too. Beside anything that says someone may need help,
 * and while someone rings, the style sheet hides it.
 */
export function TourOffer() {
  const words = useWords();
  const t = words.tour;
  const router = useRouter();
  const [asking, setAsking] = useState(offersTour);
  const box = useRef<HTMLElement>(null);
  const place = useRef<HTMLSpanElement>(null);
  const pressed = useRef(false);
  const me = useMe();
  const talking = useElephantOpen();

  useEffect(() => {
    if (!asking) {
      // The button they pressed is gone, so the keyboard goes on from its place.
      if (cameBackTo(TODAY) || pressed.current) place.current?.focus();
      pressed.current = false;
      return;
    }
    // It counts only once it can be seen, because a ring may hide it for the whole visit. Next may
    // also have kept this page while they took the tour from somewhere else.
    const seen = new ResizeObserver(() => {
      if (!box.current?.offsetHeight) return;
      if (offersTour()) offered();
      else setAsking(false);
    });
    seen.observe(box.current!);
    return () => seen.disconnect();
  }, [asking]);

  if (talking && asking) setAsking(false); // they pressed him, so he has nothing left to ask
  useEffect(() => {
    if (talking) answered();
  }, [talking]);

  function answer() {
    pressed.current = true;
    answered();
    setAsking(false);
  }

  if (!asking) return <span ref={place} tabIndex={-1} className="absolute outline-none" />;
  return (
    <section
      ref={box}
      aria-labelledby="tour-offer"
      className={`tour-offer flex flex-col gap-3 ${me?.tell_stays ? "he-asks" : `rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}`}
    >
      {me?.tell_stays && (
        <div className="flex flex-col gap-1">
          <p className="text-2xl font-semibold wrap-anywhere">
            {me.name_is_made_up ? words.today.helloThere : words.today.hello(me.name)}
          </p>
          <p className="text-xl">{t.tell}</p>
        </div>
      )}
      <h2 id="tour-offer" className="text-xl font-semibold">
        {t.ask}
      </h2>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className={me?.tell_stays ? `${primary} min-h-12! w-auto! flex-1 px-4! text-xl!` : half}
          onClick={() => {
            startedFrom(TODAY);
            answer();
            router.push(TOUR);
          }}
        >
          {t.yes}
        </button>
        <button type="button" className={half} onClick={answer}>
          {words.ring.notNowButton}
        </button>
      </div>
    </section>
  );
}
