"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { TOUR } from "@/lib/made-up";
import { answered, cameBackTo, offered, offersTour, startedFrom } from "@/lib/tour";
import { secondary } from "@/lib/ui";
import { boxed } from "./columns";
import { JudgesRoute } from "./judges-route";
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
 * Today asks once whether to show the app around. Beside anything that says someone may need help,
 * and while someone rings, the style sheet hides it. A judge gets their own way round instead.
 */
export function TourOffer() {
  return useMe()?.is_judge ? <JudgesRoute /> : <Offer />;
}

function Offer() {
  const words = useWords();
  const t = words.tour;
  const router = useRouter();
  const [asking, setAsking] = useState(offersTour);
  const box = useRef<HTMLElement>(null);
  const place = useRef<HTMLSpanElement>(null);
  const pressed = useRef(false);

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
      className={`tour-offer flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}
    >
      <h2 id="tour-offer" className="text-xl font-semibold">
        {t.ask}
      </h2>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className={half}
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
