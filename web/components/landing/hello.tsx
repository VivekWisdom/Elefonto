"use client";

import { useEffect, useState } from "react";
import { htmlLang } from "@/lib/languages";
import { useChosenLanguage } from "../screens";
import { usePage } from "./in-language";
import { Held } from "./string-phone";
import { HELLOS } from "./words";

/**
 * The top of the page. The elephant says hello once in every language, ends where it began, and says
 * another whenever it's pressed. A language chosen above it is the next one it says.
 */
export function Hello({ children, ...held }: React.ComponentProps<typeof Held>) {
  const [said, setSaid] = useState(0);
  const [pressed, setPressed] = useState(0);
  const [lang, word] = HELLOS[said % HELLOS.length];
  const chosen = useChosenLanguage();
  const { t } = usePage();
  const [heard, setHeard] = useState(chosen);

  if (chosen !== heard) {
    setHeard(chosen);
    setSaid(HELLOS.findIndex(([language]) => language === htmlLang(chosen)));
    setPressed(pressed + 1);
  }

  useEffect(() => {
    if (pressed || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timers = HELLOS.map((_, at) => setTimeout(() => setSaid(at + 1), (at + 1) * 1800));
    return () => timers.forEach(clearTimeout);
  }, [pressed]);

  return (
    <div className="hops" data-hop={pressed ? 1 + (pressed % 2) : undefined}>
      <Held {...held}>
        {children}
        <span
          key={said}
          lang={lang}
          aria-hidden
          className="pop on-paper absolute opacity-[calc(var(--drop)-0.01)] right-[57%] bottom-5 origin-bottom-right rounded-3xl rounded-br-none px-4 py-2 text-xl font-semibold whitespace-nowrap max-md:[&:lang(ml)]:px-3 max-md:[&:lang(ml)]:text-lg md:right-[55%] md:bottom-[calc(0.3*var(--elephant))] md:px-6 md:text-[clamp(1.25rem,calc(0.16*var(--elephant)),2rem)]"
        >
          {word}
        </span>
        <button
          type="button"
          aria-label={t.top.hello}
          onClick={() => {
            setPressed(pressed + 1);
            setSaid(said + 1);
          }}
          className="absolute bottom-0 left-[calc(50%-0.2*var(--elephant))] h-(--elephant) w-[calc(1.1*var(--elephant))] cursor-pointer rounded-3xl focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground"
        />
      </Held>
    </div>
  );
}
