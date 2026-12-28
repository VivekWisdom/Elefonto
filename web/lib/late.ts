import { useSyncExternalStore } from "react";

/** One thing that came after they had left the screen it was for, until it is seen. */
export function kept<T>() {
  let now: T | null = null;
  const watching = new Set<() => void>();
  function watch(changed: () => void) {
    watching.add(changed);
    return () => void watching.delete(changed);
  }

  function keep(to: T | null | ((now: T | null) => T | null)) {
    const next = to instanceof Function ? to(now) : to;
    if (now === next) return;
    now = next;
    watching.forEach((changed) => changed());
  }
  const useKept = () => useSyncExternalStore(watch, () => now, () => null);
  return [keep, useKept] as const;
}

/** That someone may need help: heard, or nobody could tell. `components/late-help.tsx` shows it. */
export const [keepHelp, useHelp] = kept<"danger" | "unsure">();

/** What was heard comes too late to do anything with it, but never too late for 112. */
export function lateHelp(danger: boolean, checked: boolean) {
  if (danger) keepHelp("danger");
  else if (!checked) keepHelp((now) => now ?? "unsure");
}
