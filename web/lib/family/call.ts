import {
  ConnectionState,
  createLocalAudioTrack,
  DisconnectReason,
  isBrowserSupported,
  type LocalAudioTrack,
  MediaDeviceFailure,
  type Participant,
  type RemoteTrack,
  type RemoteTrackPublication,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
import { isLanguage, type Language } from "../languages.ts";
import { MOST, type News, plays, readNews, readStatus, type Someone, type Sound, type Status } from "./room.ts";

/**
 * A family call in LiveKit. What it shows and plays is worked out in `room.ts`. Nothing said here is
 * kept or logged.
 */

const TOPIC = "family"; // as in the worker
/** Shown as speaking for a little longer, so that the light doesn't flicker between two words. */
const SPEAKS_MS = 900;

export type Snapshot = {
  me: Someone;
  others: Someone[];
  status: Status | null;
  /** Whether the AI is in the room right now, taken from the room itself. */
  ai: boolean;
  mic: "on" | "off" | "none";
  /** The browser plays nothing until something is pressed. */
  silent: boolean;
  comingBack: boolean;
  /** Who spoke last, apart from me. */
  spoke: string | null;
};

/**
 * How a call ended. Only `lost` is worth trying again by itself. A phone that puts the page to sleep
 * ends it that way too.
 */
export type End = "left" | "ended" | "out" | "elsewhere" | "lost";

type Handlers = {
  onChange: (now: Snapshot) => void;
  onNews: (news: News) => void;
  onEnd: (why: End) => void;
};

export function canCall() {
  return isBrowserSupported();
}

/** Why there is no microphone. `blocked` can be put right by them, the rest can't. */
export type NoMic = "blocked" | "missing";

const MIC = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };

/** Everyone else's own voice, the AI's in my language, and its greeting. */
const VOICES = MOST - 1 + 2;
const free: HTMLAudioElement[] = [];
let silence: MediaStream | undefined;

/**
 * Some phones let a page play only through what was started in a press. Whoever comes in later must be
 * heard too, so one press starts a player for every voice there can be, with silence in it.
 */
function unlockPlayers() {
  try {
    silence ??= new AudioContext().createMediaStreamDestination().stream;
  } catch {
    return; // then the call shows a button once something is refused
  }
  const all = document.querySelectorAll<HTMLAudioElement>("audio[data-family]").length;
  for (let more = all; more < VOICES; more++) free.push(player());
  for (const one of free) {
    one.srcObject = silence;
    void one.play().catch(() => null);
  }
}

function player() {
  const element = document.createElement("audio");
  element.dataset.family = "";
  element.hidden = true;
  document.body.append(element);
  return element;
}

/** Asks for the microphone. Without it they can still listen and read, so it never fails. */
async function microphone(): Promise<LocalAudioTrack | NoMic> {
  try {
    return await createLocalAudioTrack(MIC);
  } catch (error) {
    const why = MediaDeviceFailure.getFailure(error);
    return why === MediaDeviceFailure.PermissionDenied ? "blocked" : "missing";
  }
}

function endOf(reason: DisconnectReason | undefined, leaving: boolean): End {
  if (leaving) return "left";
  switch (reason) {
    case DisconnectReason.PARTICIPANT_REMOVED:
      return "out";
    case DisconnectReason.ROOM_DELETED:
    case DisconnectReason.ROOM_CLOSED:
      return "ended";
    case DisconnectReason.DUPLICATE_IDENTITY:
      return "elsewhere";
    default:
      return "lost";
  }
}

export type FamilyRoom = Awaited<ReturnType<ReturnType<typeof prepare>["enter"]>>;

/**
 * To be called in the press on "Come in" itself, before anything is waited for: only then may the
 * page play sound, on an iPhone too.
 */
export function prepare() {
  const room = new Room({ audioCaptureDefaults: MIC });
  unlockPlayers();
  void room.startAudio().catch(() => null); // if it is refused, the call says so with a button
  const asked = microphone();

  /** Frees the microphone if it doesn't come to a call. */
  async function giveUp() {
    const track = await asked;
    if (typeof track !== "string") track.stop();
    await room.disconnect();
  }

  async function enter(access: { url: string; token: string }, first: Language, handlers: Handlers) {
    let language = first;
    let leaving = false;
    let reconnecting = false;
    let mic: Snapshot["mic"] = "none";
    let refused = false;
    let spoke: string | null = null;
    let noMic: NoMic | null = null;
    const elements = new Map<RemoteTrack, HTMLAudioElement>();
    const spokeAt = new Map<string, number>();
    let voices = new Set<string>();
    let quiet: ReturnType<typeof setTimeout> | undefined;

    // The browser often knows that the network has gone long before LiveKit does.
    const comingBack = () => reconnecting || !navigator.onLine;
    const people = () => [...room.remoteParticipants.values()].filter((one) => !one.isAgent);
    const languageOf = (one: Participant) =>
      isLanguage(one.attributes.language) ? one.attributes.language : null;
    const me = () => ({ identity: room.localParticipant.identity, language });
    const ai = () => [...room.remoteParticipants.values()].some((one) => one.isAgent);

    const shown = (one: Participant): Someone => ({
      identity: one.identity,
      name: one.attributes.name || one.name || "?",
      language: languageOf(one),
      host: one.attributes.host === "1",
      speaking: voices.has(one.identity) || Date.now() - (spokeAt.get(one.identity) ?? 0) < SPEAKS_MS,
      muted: !one.isMicrophoneEnabled,
    });

    function change() {
      const micOn = room.localParticipant.isMicrophoneEnabled;
      const own = room.localParticipant.getTrackPublication(Track.Source.Microphone);
      // While it comes back, LiveKit publishes it anew. To them nothing about it has changed.
      if (!comingBack()) mic = micOn ? "on" : own ? "off" : "none";
      handlers.onChange({
        me: { ...shown(room.localParticipant), language },
        others: people().map(shown),
        status: readStatus(room.metadata),
        ai: ai(),
        mic,
        silent: refused || !room.canPlaybackAudio,
        comingBack: comingBack(),
        spoke,
      });
    }

    /** Every sound in the room, and which of them this page plays. */
    function arrange() {
      const all = [...room.remoteParticipants.values()].flatMap((one) =>
        [...one.audioTrackPublications.values()].map((track) => ({
          track: track as RemoteTrackPublication,
          sound: { from: one.identity, isAgent: one.isAgent, name: track.trackName } satisfies Sound,
        })),
      );
      const languages = new Map(people().map((one) => [one.identity, languageOf(one)]));
      const sounds = all.map(({ sound }) => sound);
      const status = readStatus(room.metadata);
      for (const { track, sound } of all) {
        const play = plays(sound, me(), languages, sounds, status);
        // LiveKit says who speaks only for people whose sound one receives. So a voice that isn't
        // played is still asked for, and the server holds it back.
        const wanted = play || !sound.isAgent;
        if (track.isDesired !== wanted) track.setSubscribed(wanted);
        if (wanted) track.setEnabled(play);
        const element = track.track && elements.get(track.track as RemoteTrack);
        if (!element || element.muted === !play) continue;
        element.muted = !play;
        // Some browsers stop a sound that is unmuted without a press.
        if (play) {
          void element.play().catch((reason) => {
            if (reason instanceof DOMException && reason.name === "NotAllowedError") refused = true;
            change();
          });
        }
      }
    }

    function putAway(track: RemoteTrack) {
      const element = elements.get(track);
      elements.delete(track);
      if (!element) return;
      track.detach(element);
      free.push(element);
    }

    const both = () => {
      arrange();
      change();
    };

    room
      .on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== Track.Kind.Audio) return;
        const element = free.pop() ?? player();
        element.srcObject = null; // or LiveKit would put the voice into the silence that all of them share
        element.muted = false;
        elements.set(track, track.attach(element) as HTMLAudioElement);
        arrange();
      })
      .on(RoomEvent.TrackUnsubscribed, (track) => {
        putAway(track);
      })
      .on(RoomEvent.TrackPublished, both)
      .on(RoomEvent.TrackUnpublished, both)
      .on(RoomEvent.TrackMuted, change)
      .on(RoomEvent.TrackUnmuted, change)
      .on(RoomEvent.LocalTrackPublished, change)
      .on(RoomEvent.LocalTrackUnpublished, change)
      .on(RoomEvent.ParticipantConnected, both)
      .on(RoomEvent.ParticipantDisconnected, both)
      .on(RoomEvent.ParticipantAttributesChanged, both)
      .on(RoomEvent.RoomMetadataChanged, both)
      .on(RoomEvent.AudioPlaybackStatusChanged, change)
      .on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
        // It comes only when something changes, also in the middle of a long sentence.
        const now = speakers.filter((one) => !one.isAgent);
        for (const identity of voices) spokeAt.set(identity, Date.now());
        voices = new Set(now.map((one) => one.identity));
        spoke = now.find((one) => !one.isLocal)?.identity ?? spoke;
        change();
        clearTimeout(quiet);
        quiet = setTimeout(change, SPEAKS_MS + 50);
      })
      .on(RoomEvent.DataReceived, (data, sender, _kind, topic) => {
        const news = topic === TOPIC && readNews(data, sender, language);
        if (news) handlers.onNews(news);
      })
      .on(RoomEvent.ConnectionStateChanged, (state) => {
        reconnecting = state === ConnectionState.Reconnecting || state === ConnectionState.SignalReconnecting;
        change();
      })
      .on(RoomEvent.Reconnected, both)
      .on(RoomEvent.Disconnected, (reason) => {
        clearTimeout(quiet);
        document.removeEventListener("visibilitychange", seen);
        window.removeEventListener("online", change);
        window.removeEventListener("offline", change);
        for (const track of [...elements.keys()]) putAway(track);
        handlers.onEnd(endOf(reason, leaving));
      });

    async function speakInto(track: LocalAudioTrack | NoMic) {
      noMic = typeof track === "string" ? track : null;
      if (typeof track !== "string") {
        await room.localParticipant.publishTrack(track, { source: Track.Source.Microphone, dtx: true });
      }
      change();
      return noMic;
    }

    /** Back on the page: after another app, a phone call or a locked screen. */
    function seen() {
      if (document.visibilityState !== "visible") return;
      void room.startAudio().catch(() => null);
      const track = room.localParticipant.getTrackPublication(Track.Source.Microphone)?.track;
      if (track?.mediaStreamTrack.readyState === "ended" && !track.isMuted) {
        void (track as LocalAudioTrack).restartTrack().catch(() => null);
      }
    }

    // First the microphone: nobody takes a place in the call while the browser still asks for it.
    const own = await asked;
    try {
      await room.connect(access.url, access.token, { autoSubscribe: false });
      await speakInto(own);
    } catch (error) {
      room.removeAllListeners();
      await giveUp();
      throw error;
    }
    document.addEventListener("visibilitychange", seen);
    window.addEventListener("online", change);
    window.addEventListener("offline", change);
    both();

    const send = (message: object, to?: string) =>
      room.localParticipant.publishData(new TextEncoder().encode(JSON.stringify(message)), {
        reliable: true,
        topic: TOPIC,
        ...(to ? { destinationIdentities: [to] } : {}),
      });

    return {
      leave() {
        leaving = true;
        return room.disconnect();
      },
      async mute(muted: boolean) {
        await room.localParticipant.setMicrophoneEnabled(!muted);
        change();
      },
      /** Asks for the microphone once more. Says why there is still none. */
      async askForMic() {
        return speakInto(await microphone());
      },
      async allowSound() {
        await room.startAudio().catch(() => null);
        refused = false;
        change();
      },
      /** Once the server has told the others: a page may change nothing about itself. */
      speaks(wanted: Language) {
        language = wanted;
        both();
      },
      sayAgain: (to: string) => send({ kind: "again", to }, to),
      sendAiAway: () => send({ kind: "stop" }),
      noMic: () => noMic,
    };
  }

  return { enter, giveUp, asked };
}
