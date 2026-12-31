import { createLocalAudioTrack, RemoteParticipant, type RemoteTrack, Room, RoomEvent, Track } from "livekit-client";
import { api } from "./api.ts";
import type { Access } from "./call.ts";
import { isQuiet } from "./elephant-voice.ts";
import { lateHelp } from "./late.ts";
import { afterClosing, type Happened, wasChecked } from "./live-talk.ts";
import { ownZone } from "./times.ts";

/**
 * One live talk with the elephant: a room for the two of them. He hears, thinks and speaks at Sarvam, and
 * every rule is kept there or on our server. This only carries sound, words and presses. Loaded at the
 * press, because LiveKit is large.
 */

export type Live = {
  /** "yes" to what he asked, or "undo:3". False if it didn't happen. */
  press: (what: string) => Promise<boolean>;
  /** The microphone is off at once. The room stays for some seconds, until the last words were looked
   * through: 112 may have to show, above whatever page is open then. */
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
  // Before he can be heard, or Android takes his voice for music (`call-sound.ts`).
  const own = await createLocalAudioTrack({ echoCancellation: true, noiseSuppression: true, autoGainControl: true });
  const room = new Room();
  const sounds = new Map<RemoteTrack, HTMLMediaElement>();
  let him: string | null = null;
  let waits = false; // they said something, and nothing shows yet that it was looked through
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
      if (wasChecked(what)) waits = false;
      if (what.type !== "low" && what.type !== "loud") return onHappened(what);
      clearTimeout(louder);
      if (what.type === "low") louder = setTimeout(() => setVolume(1), LOW_MS);
      setVolume(what.type === "low" ? LOW : 1);
    })
    .on(RoomEvent.ParticipantDisconnected, () => void room.disconnect()) // there is only him
    .on(RoomEvent.Disconnected, () => {
      sounds.forEach((element) => element.remove());
      if (waits) lateHelp(false, false); // the line broke before he could answer
      onEnd();
    });
  room.registerTextStreamHandler(WORDS, async (reader, { identity }) => {
    const who = identity === room.localParticipant.identity ? "me" : "him";
    let text = "";
    if (who === "him") waits = false; // he answers only what was looked through
    try {
      for await (const more of reader) {
        if (who === "me") waits = true;
        onWords(who, (text += more));
      }
    } catch {
      // He was interrupted, or the talk is over. What was said until then stands there.
    }
  });

  const ask = async (payload: string) => {
    if (!him) return null;
    return room.localParticipant
      .performRpc({ destinationIdentity: him, method: "press", payload, responseTimeout: 8000 })
      .catch(() => null);
  };
  const leave = () => {
    room.removeAllListeners(RoomEvent.Disconnected);
    sounds.forEach((element) => element.remove());
    const speaks = room.localParticipant.isSpeaking;
    own.stop();
    void ask("close").then((answer) => {
      const { danger, checked } = afterClosing(answer, waits || (him !== null && speaks));
      lateHelp(danger, checked);
      return room.disconnect();
    });
  };
  // Closed while he still connects: the microphone is off at once, and not only once he is there.
  const closed = setInterval(() => gone() && own.stop(), 100);
  try {
    await room.connect(url, token);
    if (!gone()) await room.localParticipant.publishTrack(own);
  } catch (error) {
    leave();
    throw error;
  } finally {
    clearInterval(closed);
  }
  if (gone()) {
    leave();
    return null;
  }
  const press = async (payload: string) => (await ask(payload)) === "ok";
  return { press, leave } satisfies Live;
}
