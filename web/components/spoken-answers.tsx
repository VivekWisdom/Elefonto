"use client";

import { setQuiet, useQuiet } from "@/lib/elephant-voice";
import { chip, heading, hint } from "@/lib/ui";
import { useWords } from "./screens";

/** For Settings: whether the elephant on Today answers aloud here. The browser keeps it. */
export function SpokenAnswers() {
  const t = useWords().tell;
  const quiet = useQuiet();
  return (
    <section className="flex flex-col gap-3">
      <fieldset className="flex flex-col gap-3">
        <legend className={`${heading} mb-3`}>{t.aloud}</legend>
        <div className="flex flex-wrap gap-3">
          {(
            [
              [false, t.aloudOn],
              [true, t.aloudOff],
            ] as const
          ).map(([to, name]) => (
            <label key={name} className={chip}>
              <input
                type="radio"
                name="aloud"
                className="sr-only"
                checked={quiet === to}
                onChange={() => setQuiet(to)}
              />
              {name}
            </label>
          ))}
        </div>
      </fieldset>
      <p className={hint}>{t.aloudAbout}</p>
    </section>
  );
}
