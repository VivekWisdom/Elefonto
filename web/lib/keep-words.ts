/** How long the words of chats are kept. Null: not at all. */
export type Keep = "30_days" | "year" | "until_deleted";

const LENGTH: Record<Keep, number> = { "30_days": 1, year: 2, until_deleted: 3 };

/**
 * What another choice means for what is saved already. A shorter time counts for that too, a longer
 * one only for new chats. After switching it off nobody knows how long the saved ones have, except
 * that those without an end are `endless`. Null: there is nothing to say.
 */
export function effectOn(
  now: { keep: Keep | null; any_saved: boolean; endless: boolean },
  to: Keep | null,
): "shorter" | "longer" | null {
  if (!to || to === now.keep || !now.any_saved) return null;
  if (now.keep) return LENGTH[to] < LENGTH[now.keep] ? "shorter" : "longer";
  if (to === "until_deleted") return "longer";
  return to === "30_days" || now.endless ? "shorter" : null;
}
