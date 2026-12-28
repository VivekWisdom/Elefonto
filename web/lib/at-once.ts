import { api } from "./api.ts";
import type { Spoken } from "./elephant-voice.ts";
import { type Card, saveAt, type Someone } from "./tell.ts";
import { ownZone } from "./times.ts";

/** What was done without a press, how he says it, and where it is taken back. */
export type Done = {
  spoken: Spoken;
  undo: string;
  /** The same words for the screen. null if they couldn't be fetched. */
  text: string | null;
  who: Someone;
  /** What was saved, if it was a reminder. */
  reminder: { date: string; time: string; note: string | null } | null;
};

type Doing = Pick<Done, "who" | "reminder"> & { path: string; json?: unknown };

/**
 * Only a complete reminder and "not today", and only if the server is certain. null means that the
 * card is shown and waits for a press, as ever. `today` is the suggestion, unless it can't be put
 * aside.
 */
export function whatToDo(card: Card, today: Someone | null): Doing | null {
  const { task, person, draft } = card;
  if (!card.at_once || !card.checked || card.outcome !== "card") return null;
  if (task === "not_today") {
    const who = person ?? today;
    if (!who || person?.is_practice) return null;
    return { path: saveAt("not_today", who), who, reminder: null };
  }
  if (task !== "remind" || !person || draft?.person_id !== person.id) return null;
  if (!draft.date || !draft.time || draft.repeat) return null;
  const { person_id, date, time, note = null } = draft;
  const json = { person_id, date, time, timezone: ownZone(), note, repeat: null };
  return { path: "/api/reminders", json, who: person, reminder: { date, time, note } };
}

/** Saves by the ordinary route. A failure is thrown, and then nothing is said to be done. */
export async function doIt({ path, json, who, reminder }: Doing): Promise<Done> {
  const made = await api<{ id: number } | undefined>(path, { method: "POST", json });
  const spoken: Spoken = made
    ? { line: "saved", reminder_id: made.id }
    : { line: "put_aside", person_id: who.id };
  const said = await api<{ text: string }>("/api/tell/line", { method: "POST", json: spoken }).catch(
    () => null, // it is saved all the same
  );
  const undo = made ? `${path}/${made.id}` : path;
  return { spoken, undo, text: said?.text ?? null, who, reminder };
}

export const takeBack = ({ undo }: Done) => api(undo, { method: "DELETE" });
