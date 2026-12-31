import type { Access } from "./call.ts";
import { api } from "./api.ts";

/** A call between two accounts. As in api/direct.py. */
export type Rings = {
  id: string;
  name: string;
  /** Null: a stranger, whom the guard lets through. */
  person_id: number | null;
  /** What a stranger said it is about, in their own words. */
  says?: string | null;
};
export type Incoming = { connected: boolean; call: Rings | null };
export type DirectState = "ringing" | "talking" | "ended";

/** An open page asks this often who rings. A notification makes it ask at once. */
export const ASK_MS = 10_000;
/** While it rings, both sides. */
export const WATCH_MS = 1_500;

const at = (id: string) => `/api/direct/${encodeURIComponent(id)}`;

export const whoRings = () => api<Incoming>("/api/direct");
export const stateOf = async (id: string) => (await api<{ state: DirectState }>(at(id))).state;
/** `answer` and `join` go to the other person, `jumbo` to the AI. */
export const goIn = (id: string, how: "answer" | "join" | "jumbo") =>
  api<Access>(`${at(id)}/${how}`, { method: "POST" });
/** `end` is hanging up or giving up. */
export const leave = (id: string, how: "decline" | "end") =>
  api(`${at(id)}/${how}`, { method: "POST" });
/** The caller closes the page while it rings. An ordinary request would be dropped with the page. */
export const endAsPageCloses = (id: string) =>
  void fetch(`${at(id)}/end`, { method: "POST", keepalive: true }).catch(() => null);
