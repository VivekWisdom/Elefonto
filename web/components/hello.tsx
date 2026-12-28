"use client";

import { useEffect, useState } from "react";
import { goOnHere } from "@/lib/focus";
import { greeted, greeting } from "@/lib/greeting";
import type { Me } from "@/lib/people";
import { hint, title } from "@/lib/ui";
import { LogoMark } from "./logo/logo-mark";
import { Petals } from "./petals";
import { useMe, useWords } from "./screens";

/**
 * Whose space this is, at the top of Today. The elephant waves when the app is opened, and petals fall
 * after a sign-in. A page that says someone may need help hides it (`data-urgent`). With `onTell` he is
 * also the button to tell him what to do. Where he has a button on every page, only the words are here. `again` when the user comes back from there.
 */
export function Hello({ onTell, again }: { onTell?: () => void; again?: boolean }) {
  const me = useMe();
  // It keeps its place, so nothing jumps under a finger when the name is known.
  return (
    <div className={`hello ${me?.tell_stays ? "min-h-12 wide:min-h-15" : "min-h-16"}`}>
      {me && <Greet me={me} again={again} onTell={me.can_tell ? onTell : undefined} />}
    </div>
  );
}

type Greeting = { me: Me; onTell?: () => void; again?: boolean };

function Greet({ me, onTell, again }: Greeting) {
  const words = useWords();
  const t = words.today;
  const [now] = useState(() => greeting(me.signed_in));
  useEffect(greeted, []);
  const waves = now !== "still";
  const hello = me.name_is_made_up ? t.helloThere : t.hello(me.name);
  const big = `${title} wide:text-5xl min-w-0 origin-left break-words ${waves ? "hello-words" : ""}`;

  return (
    <div className="relative flex items-center gap-4">
      {now === "signed-in" && <Petals className="fixed inset-0 z-10" third="#e0ab74" />}
      {onTell ? (
        <>
          <span className="relative shrink-0">
            <LogoMark
              state="welcome"
              moves={waves}
              className={`size-16 rounded-full ${waves ? "pop" : ""}`}
            />
            <Microphone />
          </span>
          <span className="min-w-0">
            <p className={big}>{hello}</p>
            {/* The whole row can be pressed. */}
            <button
              ref={again ? goOnHere : undefined}
              type="button"
              data-tour="tell"
              onClick={onTell}
              className={`${hint} text-left after:absolute after:inset-0 after:rounded-full focus-visible:outline-none focus-visible:after:outline-4 focus-visible:after:outline-offset-4 focus-visible:after:outline-foreground`}
            >
              {words.tell.open}
            </button>
          </span>
        </>
      ) : (
        <>
          {!me.tell_stays && (
            <LogoMark state="welcome" moves={waves} className={`size-16 ${waves ? "pop" : ""}`} />
          )}
          <p className={big}>{hello}</p>
        </>
      )}
    </div>
  );
}

function Microphone() {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className="absolute -right-1 -bottom-1 size-7 rounded-full border-2 border-background bg-accent fill-none stroke-white stroke-2 p-0.5"
    >
      <rect x="9" y="4" width="6" height="10" rx="3" className="fill-white" />
      <path d="M6.5 11.5a5.5 5.5 0 0 0 11 0M12 17v3" strokeLinecap="round" />
    </svg>
  );
}
