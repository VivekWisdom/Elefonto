import { api } from "./api.ts";
import type { Card, Told } from "./tell.ts";

/**
 * Whether what he understood was of use: the card was pressed, or closed, or "That's wrong". The server
 * adds it up and is told nothing else. Each sentence counts once, and a count that fails is dropped.
 */
const counted = new WeakSet<Told>();
let waiting: Card | null = null; // the card on the screen, until a press

function count(what: "pressed" | "closed" | "wrong", { told, task }: Card) {
  if (!told) return; // someone may be in danger, or the server is an older one
  const json = { what, language: told.language, task: task ?? null };
  void api("/api/tell/count", { method: "POST", json }).catch(() => null);
}

/** Only a card with something to press. A recap or a list of examples is the answer itself. */
const waits = ({ outcome, task }: Card) =>
  outcome === "by_hand" ||
  outcome === "who" ||
  (outcome === "card" && task !== "last_time" && task !== "help");

/** What is on the screen now. null: nothing that waits. */
export function shows(card: Card | null) {
  waiting = card?.checked && card.told && waits(card) && !counted.has(card.told) ? card : null;
}

function settle(what: "pressed" | "closed") {
  if (!waiting?.told) return;
  counted.add(waiting.told);
  count(what, waiting);
  waiting = null;
}

export const pressed = () => settle("pressed");
/** They left, or say something else. After a press it changes nothing. */
export const closed = () => settle("closed");
export const wrong = (card: Card) => count("wrong", card);
