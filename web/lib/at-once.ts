import { api } from "./api.ts";
import type { Spoken } from "./elephant-voice.ts";
import { kept } from "./late.ts";
import { type Card, saveAt, type Someone } from "./tell.ts";
import { ownZone } from "./times.ts";

/** What was done without a press, how he says it, and where it is taken back. */
export type Done = {
  spoken: Spoken;
  /** null if they were put aside already: Undo would bring back more than was there before. */
  undo: string | null;
  /** The same words for the screen. null if they couldn't be fetched. */
  text: string | null;
  who: Someone;
  /** What was saved, if it was a reminder. */
  reminder: { date: string; time: string } | null;
};

type Doing = Pick<Done, "who" | "reminder"> & { path: string; json?: unknown };

/**
 * Only a complete reminder and "not today", and only if the server is certain. null means that the
 * card is shown and waits for a press, as ever. `today` is the suggestion the user saw, unless it can't
 * be put aside. Whether someone named can be, the server has decided: they may be for practice.
 */
export function whatToDo(card: Card, today: Someone | null): Doing | null {
  const { task, person, draft } = card;
  if (!card.at_once || !card.checked || card.outcome !== "card") return null;
  if (task === "not_today") {
    const who = person ?? today;
    if (!who) return null;
    return { path: saveAt("not_today", who), who, reminder: null };
  }
  if (task !== "remind" || !person || draft?.person_id !== person.id) return null;
  if (!draft.date || !draft.time || draft.repeat || draft.note) return null;
  const { person_id, date, time } = draft;
  const json = { person_id, date, time, timezone: ownZone(), note: null, repeat: null };
  return { path: "/api/reminders", json, who: person, reminder: { date, time } };
}

/** Told to the page behind him, so that it shows what has changed. */
export const DID = "elephant-did";
const tellThePage = () => void window.dispatchEvent(new Event(DID));

/** Saves by the ordinary route. A failure is thrown, and then nothing is said to be done. */
export async function doIt({ path, json, who, reminder }: Doing): Promise<Done> {
  const made = await api<{ id: number } | { already: boolean } | undefined>(path, {
    method: "POST",
    json,
  });
  tellThePage();
  // "Not today" was answered with nothing until the server could say whether they were put aside.
  const saved = made && "id" in made;
  const spoken: Spoken = saved
    ? { line: "saved", reminder_id: made.id }
    : { line: "put_aside", person_id: who.id };
  const said = await api<{ text: string }>("/api/tell/line", { method: "POST", json: spoken }).catch(
    () => null, // it is saved all the same
  );
  const undo = saved ? `${path}/${made.id}` : made?.already ? null : path;
  return { spoken, undo, text: said?.text ?? null, who, reminder };
}

export async function takeBack({ undo }: Done) {
  if (!undo) return;
  await api(undo, { method: "DELETE" });
  tellThePage();
}

// --- saved after they had left the screen. Today shows it, with Undo, also if they come back later

export const [keepLate, useLate] = kept<Done>();
