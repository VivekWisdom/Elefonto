/** Whether a draft was refused only because nobody knows who is speaking: a man or a woman. */
export const asksWhoSpeaks = (reason: unknown) =>
  (reason as { detail?: unknown } | null | undefined)?.detail === "who_speaks";

type After<T> = { draft: T } | { unsaved: unknown } | { refused: unknown };

/** Once they chose. The draft is asked for once more, never again by itself. */
export async function saveAndDraft<T>(
  save: () => Promise<unknown>,
  draft: () => Promise<T>,
): Promise<After<T>> {
  try {
    await save();
  } catch (unsaved) {
    return { unsaved };
  }
  try {
    return { draft: await draft() };
  } catch (refused) {
    return { refused };
  }
}
