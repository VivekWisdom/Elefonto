import type { LogoState } from "../../../web/lib/logo-motion.ts";
import type { Words } from "../words.ts";
import { Refused } from "./api.ts";
import type { Kind, Ring } from "./ring.ts";

/** What the call screen shows. It follows `web/app/call/call-screen.tsx`. */

export type CallStatus = { state: string; outcome?: string | null };

export type Phase =
  | "ringing"
  | "connecting"
  | "live"
  | "ended"
  | "blocked"
  | "failed"
  | "stopped"
  | "busy"
  | "usedUp";

export type Call = {
  ring: Ring;
  phase: Phase;
  status: CallStatus | null;
  aiHere: boolean;
  caption: string | null;
  muted: boolean;
  speaker: boolean;
  /** The chat with the AI is written down for `name`, unless they say no. Null: it isn't. */
  written: { name: string; answer: "none" | "asking" | "no" | "failed" } | null;
};

export type CallEvent =
  | { type: "ring"; ring: Ring }
  | { type: "answered" }
  | { type: "audio" }
  | { type: "status"; status: CallStatus }
  | { type: "ai"; here: boolean }
  | { type: "caption"; text: string }
  | { type: "muted"; on: boolean }
  | { type: "speaker"; on: boolean }
  | { type: "written"; name: string }
  | { type: "dontWrite"; answer: "asking" | "no" | "failed" }
  | { type: "over"; phase: Phase }
  | { type: "closed" };

const fresh = (ring: Ring): Call => ({
  ring,
  phase: "ringing",
  status: null,
  // Only its own call begins with the AI. In the others, the room tells if one is there.
  aiHere: ring.kind === "call",
  caption: null,
  muted: false,
  speaker: false,
  written: null,
});

export const inCall = (call: Call | null) => call?.phase === "connecting" || call?.phase === "live";

export function next(call: Call | null, event: CallEvent): Call | null {
  if (event.type === "ring") return inCall(call) ? call : fresh(event.ring);
  if (!call) return null;
  switch (event.type) {
    case "answered":
      // When they talk again, nothing is left over from the call before.
      return { ...(call.phase === "ringing" ? call : fresh(call.ring)), phase: "connecting" };
    case "audio":
      return call.phase === "connecting" ? { ...call, phase: "live" } : call;
    case "status":
      return { ...call, status: event.status };
    case "ai":
      return { ...call, aiHere: event.here };
    case "caption":
      return { ...call, caption: event.text };
    case "muted":
      return { ...call, muted: event.on };
    case "speaker":
      return { ...call, speaker: event.on };
    case "written":
      return { ...call, written: { name: event.name, answer: "none" } };
    case "dontWrite":
      return { ...call, written: call.written && { ...call.written, answer: event.answer } };
    case "over":
      // Nothing to show for a ring that wasn't answered. A reason already shown stays.
      if (call.phase === "ringing") return null;
      return inCall(call) ? { ...call, phase: event.phase } : call;
    case "closed":
      return null;
  }
}

/** Why a call couldn't start. */
export function whyNot(error: unknown, kind: Kind = "call"): Phase {
  // Browsers say the first, LiveKit's WebRTC the second, and its errors are not `Error`s.
  const name = (error as { name?: unknown } | null)?.name;
  if (name === "NotAllowedError" || name === "SecurityError") return "blocked";
  if (error instanceof Refused) {
    if (error.status === 409 && error.detail === "stopped") return "stopped";
    // Only a full line is worth trying again soon. The others are limits for the day.
    if (error.status === 429) return error.detail === "busy" ? "busy" : "usedUp";
    // Another account's ring that is gone: they hung up first.
    if (kind !== "call" && [404, 409, 410].includes(error.status)) return "ended";
  }
  return "failed";
}

export type View = {
  title: string;
  /** Says whether an AI is on the line, for as long as the call lasts. */
  note: string | null;
  caption: string | null;
  /** Null when someone may need help: then nothing should be cute. */
  logo: LogoState | null;
  emergency: boolean;
  /** The two on the line, with an interpreter between them who can be sent away. */
  translating: boolean;
  controls: "answer" | "inCall" | "over";
  canTalkAgain: boolean;
  /** That the chat is written down, or that it isn't after their no. */
  written: string | null;
  /** "Don't write it down". */
  canRefuse: boolean;
  refuseFailed: boolean;
};

/** While it rings, words and buttons come first: a small picture, and none beside larger text. */
export const pictureSize = (ringing: boolean, fontScale: number) =>
  !ringing ? 144 : fontScale < 1.15 ? 72 : 0;

export function view(call: Call, words: Words): View {
  const { phase, status, aiHere } = call;
  const live = phase === "live";
  const emergency = status?.outcome === "emergency";
  const translating = live && status?.state === "translating";
  const together = translating || (live && status?.state === "connected");
  const stopped = phase === "stopped" || (phase === "ended" && status?.outcome === "stopped");
  const waiting = phase === "ringing" || inCall(call);
  // Two accounts, or a call for help: people, and no AI unless the room says so.
  const { kind, userName } = call.ring;
  const people = kind !== "call";
  // There was no line to join, so nothing has come of it yet. The room says something if there was.
  const notJoined = kind === "help" && (phase === "ended" || phase === "failed") && !status;
  const helpNeeded = (kind === "help" && waiting && !together) || notJoined;

  // In time to say no before the first word. Once they talk, they can tell the AI, and only what
  // came of a no is shown, or one that failed after they answered would go unnoticed.
  const pressed = call.written !== null && call.written.answer !== "none";
  const alone = inCall(call) && !together && !emergency;
  const written = phase === "ringing" || (pressed && alone) ? call.written : null;

  const titles: Record<Phase, string> = {
    ringing: words.ready,
    connecting: words.connecting,
    live: words.live,
    ended: words.ended,
    blocked: words.blocked,
    failed: words.callFailed,
    stopped: words.stopped,
    busy: words.busy,
    usedUp: words.usedUp,
  };
  const note = () => {
    if (people) return live && aiHere ? words.aiWillTalk : null;
    if (!together) return words.aiWillTalk;
    if (translating) return words.aiIsTranslating;
    return aiHere ? words.aiIsLeaving : words.aiHasLeft;
  };
  return {
    title: emergency
      ? words.callNow112
      : stopped
        ? words.stopped
        : together || (people && live)
          ? words.bothOnLine
          : helpNeeded
            ? words.mayNeedHelp(userName)
            : titles[phase],
    note: notJoined ? words.ringThem : !emergency && waiting ? note() : null,
    caption: translating && !emergency ? call.caption : null,
    // Hidden when someone may need help.
    logo: emergency || kind === "help" ? null : logoFor(call),
    emergency,
    translating: translating && !emergency,
    controls: phase === "ringing" ? "answer" : inCall(call) ? "inCall" : "over",
    // Calling another account back is done in the app's own screens.
    canTalkAgain: !people && !waiting && !stopped && !emergency && phase !== "usedUp",
    written: written && (written.answer === "no" ? words.notWritten : words.writes(written.name)),
    canRefuse: written !== null && written.answer !== "no",
    refuseFailed: written?.answer === "failed",
  };
}

/** The elephant is the AI, so it leaves the logo only once the AI has left the call. */
function logoFor({ phase, status, aiHere, ring }: Call): LogoState {
  // No AI, no elephant.
  if (ring.kind !== "call") return aiHere ? "company" : "together";
  if (phase === "ringing") return "ringing";
  if (phase === "live") {
    if (status?.state === "connected" && !aiHere) return "together";
    return !status || status.state === "opening" ? "hello" : "company";
  }
  const talked = status?.outcome === "connected" || status?.outcome === "companion";
  return phase === "ended" && talked ? "goodbye" : "calm";
}
