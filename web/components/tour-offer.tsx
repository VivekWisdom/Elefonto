"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { TOUR } from "@/lib/made-up";
import { answered, cameBackTo, offered, offersTour, startedFrom } from "@/lib/tour";
import { secondary } from "@/lib/ui";
import { useWords } from "./screens";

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
 * and while someone rings, the style sheet hides it.
 */
export function TourOffer() {
  const words = useWords();
  const t = words.tour;
  const router = useRouter();
  const [asking, setAsking] = useState(offersTour);
  const place = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (asking) offered();
    else if (cameBackTo(TODAY)) place.current?.focus();
  }, [asking]);

  function answer() {
    answered();
    setAsking(false);
  }

  if (!asking) return <span ref={place} tabIndex={-1} className="absolute outline-none" />;
  return (
    <section
      aria-labelledby="tour-offer"
      className="tour-offer flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4"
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
