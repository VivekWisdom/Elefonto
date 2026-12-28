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
  /** The reminder that was made or changed. */
  id?: number;
  /** What was saved, if it was a reminder. */
  reminder: { date: string; time: string } | null;
  /** Another day or time for one that was there: Undo writes this back. */
  was?: object;
};

type Doing = Pick<Done, "who" | "reminder" | "was"> & { path: string; json?: unknown };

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
  if (task === "move" && person && card.was && draft?.id && draft.date && draft.time) {
    const { id, date, time } = draft;
    const [was, json] = [card.was, draft].map((one) => ({
      person_id: one.person_id,
      date: one.date,
      time: one.time ?? null,
      note: one.note ?? null,
      repeat: one.repeat ?? null,
      timezone: ownZone(),
    }));
    return { path: `/api/reminders/${id}`, json, was, who: person, reminder: { date, time } };
  }
  if (task !== "remind" || !person || draft?.person_id !== person.id) return null;
  if (!draft.date || !draft.time || draft.repeat || draft.note) return null;
  const { person_id, date, time } = draft;
  const json = { person_id, date, time, timezone: ownZone(), note: null, repeat: null };
  return { path: "/api/reminders", json, who: person, reminder: { date, time } };
}

/** Told to the page behind him, so that it shows what has changed. */
export const DID = "elephant-did";
export const tellThePage = () => void window.dispatchEvent(new Event(DID));

/** Saves by the ordinary route. A failure is thrown, and then nothing is said to be done. */
export async function doIt({ path, json, who, reminder, was }: Doing): Promise<Done> {
  const answer = await api<{ id: number } | { already: boolean } | undefined>(path, {
    method: was ? "PUT" : "POST",
    json,
  });
  const made = was ? { id: Number(path.split("/").pop()) } : answer;
  tellThePage();
  // "Not today" was answered with nothing until the server could say whether they were put aside.
  const saved = made && "id" in made;
  const spoken: Spoken = saved
    ? { line: "saved", reminder_id: made.id }
    : { line: "put_aside", person_id: who.id };
  const said = await api<{ text: string }>("/api/tell/line", { method: "POST", json: spoken }).catch(
    () => null, // it is saved all the same
  );
  const undo = saved ? `/api/reminders/${made.id}` : made?.already ? null : path;
  const id = saved ? made.id : undefined;
  return { spoken, undo, text: said?.text ?? null, who, id, reminder, was };
}

export async function takeBack({ undo, was }: Done) {
  if (!undo) return;
  await api(undo, was ? { method: "PUT", json: was } : { method: "DELETE" });
  tellThePage();
}

/** Whether what he heard over his own voice is only his own voice: nearly all of it is what he said. */
export function isHisOwn(heard: string, his: string | null) {
  const words = (text: string) => text.toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];
  const [theirs, own] = [words(heard), new Set(words(his ?? ""))];
  return theirs.length > 0 && theirs.filter((word) => own.has(word)).length >= theirs.length * 0.7;
}

// --- saved after they had left the screen. Today shows it, with Undo, also if they come back later

export const [keepLate, useLate] = kept<Done>();
