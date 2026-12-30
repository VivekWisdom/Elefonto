import { type Allowed } from "./phone-app.ts";
import type { Words } from "./words/index.ts";

/** Someone the user can choose, or has chosen, to be told. */
export type OneOfThem = { id: number; name: string; told: boolean };
/** unknown: their phone fell silent. fine: they said that they are fine. */
export type State = "on" | "unknown" | "over" | "fine";
export type MyAlert = {
  id: string;
  at: string;
  minutes: number;
  state: State;
  twice: boolean;
  told: string[];
};
export type Mine = { on: boolean; paused: boolean; people: OneOfThem[]; alerts: MyAlert[] };
/** What someone who was told sees. */
export type Told = { id: string; person_id: number; name: string; minutes: number; state: State };

export const PATH = "/api/long-calls";

/** What the phone's own notices say. `{0}` stands for the names, which only the phone puts in. */
export function saysOnPhone({ longCalls: t }: Words) {
  const { title, fine, saidFine, failed, stopped } = t;
  return { title, alert: t.alert("{0}"), fine, saidFine, failed, stopped };
}

/** Whether anything can go out: the notices have to be seen, and one kind of call has to be watched. */
export const works = ({ notices, calls, whatsapp }: Allowed) =>
  Boolean(notices && (calls || whatsapp));

/** How long by now. It goes on counting only while the call is known to go on. */
export const minutesNow = ({ minutes, state }: Told, seenAt: number, now: number) =>
  minutes + (state === "on" ? Math.max(0, Math.floor((now - seenAt) / 60_000)) : 0);
