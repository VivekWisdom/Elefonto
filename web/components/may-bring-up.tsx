import { hint } from "@/lib/ui";
import { useWords } from "./screens";

/** Ticked beforehand, and seen before anything is saved, so that a surprise can be left out. */
export function MayBringUp({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  const t = useWords().moment;
  return (
    <label className="flex items-start gap-4 text-xl">
      <input
        type="checkbox"
        checked={on}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-1 size-6 shrink-0 accent-accent"
      />
      <span>
        {t.ai}
        <span className={`block ${hint}`}>{t.aiHintOn}</span>
      </span>
    </label>
  );
}
