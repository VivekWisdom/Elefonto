import type { Card } from "./tell";
import { unlock } from "./elephant-voice.ts";
import { closeEar, openEar } from "./hear-yes.ts";
import { kept } from "./late.ts";

/** Whether the elephant is open over the pages with tabs. He opens only by a press. */
const [keepOpen, useOpen] = kept<true>();
export const useElephantOpen = () => useOpen() !== null;

export function openElephant() {
  unlock(); // sound and the loudness meter both want a press
  openEar();
  keepOpen(true);
}

export function closeElephant() {
  closeEar();
  keepOpen(null);
}

/** Whether he goes on listening once this is on the screen, or first waits for a press. */
export function goesOnAfter({ outcome, task, checked }: Card) {
  if (!checked || outcome === "danger" || outcome === "who") return false; // 112, or a name to press
  if (outcome !== "card") return true;
  return task === "open" || task === "last_time" || task === "suggest" || task === "help";
}
