"use client";

import { useEffect, useState } from "react";
import { greeted, greeting } from "@/lib/greeting";
import type { Me } from "@/lib/people";
import { title } from "@/lib/ui";
import { LogoMark } from "./logo/logo-mark";
import { Petals } from "./petals";
import { useMe, useWords } from "./screens";

/**
 * Whose space this is, at the top of Today. The elephant waves when the app is opened, and petals fall
 * after a sign-in. A page that says someone may need help hides it (`data-urgent`). He has a button on
 * every page, so only the words are here.
 */
export function Hello() {
  const me = useMe();
  // It keeps its place, so nothing jumps under a finger when the name is known.
  return (
    <div className={`hello ${me?.tell_stays ? "min-h-12 wide:min-h-15" : "min-h-16"}`}>
      {me && <Greet me={me} />}
    </div>
  );
}

function Greet({ me }: { me: Me }) {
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
      {!me.tell_stays && (
        <LogoMark state="welcome" moves={waves} className={`size-16 ${waves ? "pop" : ""}`} />
      )}
      <p className={big}>{hello}</p>
    </div>
  );
}
