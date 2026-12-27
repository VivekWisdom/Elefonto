"use client";

import type { SpeaksAs } from "@/lib/people";
import { chip, hint, label } from "@/lib/ui";
import { Fold } from "./fold";
import { useWords } from "./screens";

/**
 * Some languages say "I will come" in another form for a man and a woman. Only the user can say
 * which, nobody has to, and until then no form that shows it is used.
 */
export function SpeaksOf({
  value,
  folded = false,
  onChange,
}: {
  value: SpeaksAs;
  /** One line that opens, where something else matters more. */
  folded?: boolean;
  onChange: (value: SpeaksAs) => void;
}) {
  const t = useWords().speaks;
  const choices: [SpeaksAs, string][] = [
    [null, t.neither],
    ["man", t.man],
    ["woman", t.woman],
  ];
  const all = (
    <fieldset aria-describedby="speaks-hint" className="flex flex-col gap-2">
      <legend className={folded ? "sr-only" : `${label} mb-2`}>{t.title}</legend>
      <div className="flex flex-wrap gap-3">
        {choices.map(([one, name]) => (
          <label key={name} className={`${chip} flex min-h-12 items-center`}>
            <input
              type="radio"
              name="speaks-as"
              checked={value === one}
              onChange={() => onChange(one)}
              className="absolute inset-0 cursor-pointer opacity-0"
            />
            {name}
          </label>
        ))}
      </div>
      <p id="speaks-hint" className={hint}>
        {t.hint}
      </p>
    </fieldset>
  );
  return folded ? <Fold title={t.title}>{all}</Fold> : all;
}
