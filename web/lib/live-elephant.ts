import { RemoteParticipant, type RemoteTrack, Room, RoomEvent, Track } from "livekit-client";
import { api } from "./api.ts";
import type { Access } from "./call.ts";
import { isQuiet } from "./elephant-voice.ts";
import type { Happened } from "./live-talk.ts";
import { ownZone } from "./times.ts";

/**
 * One live talk with the elephant: a room for the two of them. He hears, thinks and speaks at Sarvam, and
 * every rule is kept there or on our server. This only carries sound, words and presses. Loaded at the
 * press, because LiveKit is large.
 */

export type Live = {
  /** "yes" to what he asked, or "undo:3". False if it didn't happen. */
  press: (what: string) => Promise<boolean>;
  leave: () => void;
};

type Handlers = {
  onHappened: (what: Happened) => void;
  onWords: (who: "me" | "him", text: string) => void;
  onEnd: () => void;
};

const TOPIC = "elephant"; // as in rooms.py
const WORDS = "lk.transcription";
const LOW = 0.15; // iPhones ignore it, and there he stops at the first word
const LOW_MS = 1500; // if it was only a noise

export async function talkToHim({ onHappened, onWords, onEnd }: Handlers, gone: () => boolean) {
  const { url, token } = await api<Access>("/api/tell/live", {
    method: "POST",
    json: { timezone: ownZone() },
  });
  if (gone()) return null;
  const room = new Room({
    audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const sounds = new Map<RemoteTrack, HTMLMediaElement>();
  let him: string | null = null;
  let louder: ReturnType<typeof setTimeout> | undefined;
  const setVolume = (to: number) => sounds.forEach((element) => (element.volume = to));

  room
    .on(RoomEvent.TrackSubscribed, (track, _publication, person: RemoteParticipant) => {
      if (track.kind !== Track.Kind.Audio || !person.isAgent) return;
      const element = track.attach();
      element.hidden = true;
      element.muted = isQuiet(); // then his answers are only on the screen
      document.body.append(element);
      sounds.set(track, element);
    })
    .on(RoomEvent.DataReceived, (data, person, _kind, topic) => {
      if (topic !== TOPIC || !person?.isAgent) return;
      him = person.identity;
      const what = JSON.parse(new TextDecoder().decode(data)) as Happened;
      if (what.type !== "low" && what.type !== "loud") return onHappened(what);
      clearTimeout(louder);
      if (what.type === "low") louder = setTimeout(() => setVolume(1), LOW_MS);
      setVolume(what.type === "low" ? LOW : 1);
    })
    .on(RoomEvent.ParticipantDisconnected, () => void room.disconnect()) // there is only him
    .on(RoomEvent.Disconnected, () => {
      sounds.forEach((element) => element.remove());
      onEnd();
    });
  room.registerTextStreamHandler(WORDS, async (reader, { identity }) => {
    const who = identity === room.localParticipant.identity ? "me" : "him";
    let text = "";
    try {
      for await (const more of reader) onWords(who, (text += more));
    } catch {
      // He was interrupted, or the talk is over. What was said until then stands there.
    }
  });

  const leave = () => {
    room.removeAllListeners(RoomEvent.Disconnected);
    sounds.forEach((element) => element.remove());
    void room.disconnect();
  };
  try {
    await room.connect(url, token);
    if (!gone()) await room.localParticipant.setMicrophoneEnabled(true);
  } catch (error) {
    leave();
    throw error;
  }
  if (gone()) {
    leave();
    return null;
  }
  const press = async (payload: string) => {
    if (!him) return false;
    try {
      const said = await room.localParticipant.performRpc({
        destinationIdentity: him,
        method: "press",
        payload,
        responseTimeout: 8000,
      });
      return said === "ok";
    } catch {
      return false;
    }
  };
  return { press, leave } satisfies Live;
}
