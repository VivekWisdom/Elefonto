import { DisconnectReason, type RemoteTrack, Room, RoomEvent, Track } from "livekit-client";

export type Access = { url: string; token: string };

export type CallStatus = {
  state:
    | "waiting"
    /** Only when their ordinary phone is rung: the AI is there, so it may ring now. */
    | "ready"
    | "ringing"
    | "opening"
    | "checking_them"
    | "checking_me"
    | "connected"
    | "translating"
    | "companion"
    | "wrap_up"
    | "ended"
    /** They were told to call 112. The AI has gone, and the line stays open for the user. */
    | "help";
  outcome?: string | null;
  note?: string | null;
  seconds_left?: number | null;
  /** The worker that has the call knows the made-up Mammi. */
  acted?: boolean;
};

/** True when the browser refused the microphone, as opposed to a call failure. */
export function isMicrophoneDenied(error: unknown) {
  return error instanceof DOMException && error.name === "NotAllowedError";
}

type Handlers = {
  onAudio?: () => void;
  onStatus?: (status: CallStatus) => void;
  /** Whether the AI is in the room right now, taken from the room itself. */
  onAi?: (present: boolean) => void;
  /** Whether the other person is here, who is never the AI. */
  onOther?: (present: boolean) => void;
  /** What the other person just said, in this one's language. */
  onCaption?: (text: string) => void;
  /** Whether the other person speaks right now. While the AI translates, their voice isn't heard. */
  onSpeaking?: (speaks: boolean) => void;
  /** `lost`: nobody hung up here, so the call may still go on without this page. */
  onEnd: (lost: boolean) => void;
  /** For the person who was called: when they may need help, stay a while even if alone. */
  waitsForHelp?: boolean;
};

// How long to wait alone in a call before hanging up, so a brief dropout doesn't end it.
const ALONE_MS = 4000;
// How long the line stays open for the user after someone was told to call 112.
const HELP_MS = 5 * 60_000;

// LiveKit hangs up when the browser takes the page away. If the page is still here after this, it stayed.
const STAYED_MS = 1000;

const CAPTION_TOPIC = "caption"; // as in rooms.py

/** Send the interpreter away. Either of the two may. */
export async function talkWithoutAi(id: string) {
  const path = `/api/calls/${encodeURIComponent(id)}/no-translation`;
  const response = await fetch(path, { method: "POST" });
  if (!response.ok) throw new Error("the AI could not be sent away");
}

/** Join a call with the microphone on, playing everyone else's audio. */
export async function joinCall({ url, token }: Access, handlers: Handlers) {
  const room = new Room({
    audioCaptureDefaults: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });
  let alone: ReturnType<typeof setTimeout> | undefined;
  let openUntil = 0;
  // Loading the page again is no hanging up: whoever remembers the call must still be able to.
  let going = false;
  const goes = () => {
    going = true;
  };
  const watch = (how: "addEventListener" | "removeEventListener") => {
    window[how]("pagehide", goes);
    window[how]("beforeunload", goes);
    document[how]("freeze", goes); // put to sleep in the background
  };
  watch("addEventListener");

  const elements = new Map<RemoteTrack, { element: HTMLMediaElement; isAi: boolean; name: string }>();
  let status: CallStatus | null = null;
  /** While the AI translates, only the translation is heard, and not the other one's own voice beneath it.
   * In doubt that voice, so that nobody sits in silence: without the AI's track for this side, which the
   * worker names (`worker/interpreter.py`), nothing is translated. Muted and not low: iPhones ignore a
   * volume. It goes on arriving, so it is back at once. */
  const chooseVoices = () => {
    const mine = `for-${room.localParticipant.identity}`;
    const translated =
      status?.state === "translating" &&
      [...elements.values()].some(({ isAi, name }) => isAi && name === mine);
    for (const { element, isAi } of elements.values()) {
      const muted = translated && !isAi;
      if (element.muted === muted) continue;
      element.muted = muted;
      // Some browsers stop a sound that is unmuted without a press.
      if (!muted) void element.play().catch(() => null);
    }
  };
  const checkAi = () => {
    const others = [...room.remoteParticipants.values()];
    handlers.onAi?.(others.some((person) => person.isAgent));
    handlers.onOther?.(others.some((person) => !person.isAgent));
  };
  const hangUp = () => {
    const left = openUntil - Date.now();
    if (left > 0) alone = setTimeout(hangUp, left);
    else void room.disconnect();
  };

  const readStatus = () => {
    if (!room.metadata) return;
    status = JSON.parse(room.metadata) as CallStatus;
    if (handlers.waitsForHelp && status.state === "help") openUntil ||= Date.now() + HELP_MS;
    chooseVoices();
    handlers.onStatus?.(status);
  };

  room
    .on(RoomEvent.TrackSubscribed, (track, publication, person) => {
      if (track.kind !== Track.Kind.Audio) return;
      const element = track.attach();
      element.hidden = true;
      document.body.append(element);
      elements.set(track, { element, isAi: person.isAgent, name: publication.trackName });
      chooseVoices();
      handlers.onAudio?.();
    })
    .on(RoomEvent.TrackUnsubscribed, (track) => {
      track.detach();
      elements.get(track)?.element.remove();
      elements.delete(track);
      chooseVoices();
    })
    .on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
      const me = room.localParticipant.identity;
      handlers.onSpeaking?.(speakers.some((one) => !one.isAgent && one.identity !== me));
    })
    .on(RoomEvent.RoomMetadataChanged, readStatus)
    .on(RoomEvent.DataReceived, (data, person, _kind, topic) => {
      if (topic !== CAPTION_TOPIC || !person?.isAgent) return;
      handlers.onCaption?.(JSON.parse(new TextDecoder().decode(data)).text);
    })
    .on(RoomEvent.ParticipantConnected, () => {
      clearTimeout(alone);
      checkAi();
    })
    .on(RoomEvent.ParticipantDisconnected, () => {
      checkAi();
      if (room.remoteParticipants.size === 0) {
        alone = setTimeout(hangUp, ALONE_MS);
      }
    })
    .on(RoomEvent.Disconnected, (reason) => {
      clearTimeout(alone);
      elements.forEach(({ element }) => element.remove());
      watch("removeEventListener");
      if (going) setTimeout(() => handlers.onEnd(true), STAYED_MS);
      else handlers.onEnd(reason !== DisconnectReason.CLIENT_INITIATED);
    });

  try {
    await room.connect(url, token);
    await room.localParticipant.setMicrophoneEnabled(true);
  } catch (error) {
    room.removeAllListeners();
    watch("removeEventListener");
    await room.disconnect();
    throw error;
  }
  readStatus();
  checkAi();
  return room;
}
