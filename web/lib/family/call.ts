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
import { type News, plays, readNews, readStatus, type Someone, type Sound, type Status } from "./room.ts";

/**
 * A family call in LiveKit. What it shows and plays is worked out in `room.ts`. Nothing said here is
 * kept, and nothing of it is written to the console.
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
  void room.startAudio().catch(() => null); // if it is refused, the call says so with a button
  const mic = microphone();

  /** Frees the microphone if it doesn't come to a call. */
  async function giveUp() {
    const track = await mic;
    if (typeof track !== "string") track.stop();
    await room.disconnect();
  }

  async function enter(access: { url: string; token: string }, first: Language, handlers: Handlers) {
    let language = first;
    let leaving = false;
    let comingBack = false;
    let refused = false;
    let spoke: string | null = null;
    let noMic: NoMic | null = null;
    const elements = new Map<RemoteTrack, HTMLMediaElement>();
    const spokeAt = new Map<string, number>();
    let quiet: ReturnType<typeof setTimeout> | undefined;

    const people = () => [...room.remoteParticipants.values()].filter((one) => !one.isAgent);
    const languageOf = (one: Participant) =>
      isLanguage(one.attributes.language) ? one.attributes.language : null;
    const me = () => ({ identity: room.localParticipant.identity, language });
    const ai = () => [...room.remoteParticipants.values()].some((one) => one.isAgent);
    const together = () => readStatus(room.metadata)?.state === "together_only";

    const shown = (one: Participant): Someone => ({
      identity: one.identity,
      name: one.attributes.name || one.name || "?",
      language: languageOf(one),
      host: one.attributes.host === "1",
      speaking: Date.now() - (spokeAt.get(one.identity) ?? 0) < SPEAKS_MS,
      muted: !one.isMicrophoneEnabled,
    });

    function change() {
      const micOn = room.localParticipant.isMicrophoneEnabled;
      handlers.onChange({
        me: { ...shown(room.localParticipant), language },
        others: people().map(shown),
        status: readStatus(room.metadata),
        ai: ai(),
        mic: micOn ? "on" : room.localParticipant.getTrackPublication(Track.Source.Microphone) ? "off" : "none",
        silent: refused || !room.canPlaybackAudio,
        comingBack,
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
      for (const { track, sound } of all) {
        const play = plays(sound, me(), languages, sounds, together());
        // LiveKit says who speaks only for people whose sound one receives. So a voice that isn't
        // played is still asked for, and the server holds it back.
        const wanted = play || !sound.isAgent;
        if (track.isDesired !== wanted) track.setSubscribed(wanted);
        if (wanted) track.setEnabled(play);
        const element = track.track && elements.get(track.track as RemoteTrack);
        if (!element || element.muted === !play) continue;
        element.muted = !play;
        // Some browsers stop a sound that is unmuted without a press.
        if (play) void element.play().catch(() => void (refused = true)).finally(change);
      }
    }

    const both = () => {
      arrange();
      change();
    };

    room
      .on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== Track.Kind.Audio) return;
        const element = track.attach();
        element.hidden = true;
        document.body.append(element);
        elements.set(track, element);
        arrange();
      })
      .on(RoomEvent.TrackUnsubscribed, (track) => {
        track.detach();
        elements.get(track)?.remove();
        elements.delete(track);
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
        for (const { identity, isAgent, isLocal } of speakers) {
          if (isAgent) continue;
          spokeAt.set(identity, Date.now());
          if (!isLocal) spoke = identity;
        }
        change();
        clearTimeout(quiet);
        quiet = setTimeout(change, SPEAKS_MS + 50);
      })
      .on(RoomEvent.DataReceived, (data, sender, _kind, topic) => {
        const news = topic === TOPIC && readNews(data, sender, language);
        if (news) handlers.onNews(news);
      })
      .on(RoomEvent.ConnectionStateChanged, (state) => {
        comingBack = state === ConnectionState.Reconnecting || state === ConnectionState.SignalReconnecting;
        change();
      })
      .on(RoomEvent.Reconnected, both)
      .on(RoomEvent.Disconnected, (reason) => {
        clearTimeout(quiet);
        document.removeEventListener("visibilitychange", seen);
        elements.forEach((element) => element.remove());
        elements.clear();
        handlers.onEnd(endOf(reason, leaving));
      });

    async function useMicrophone(track: LocalAudioTrack | NoMic) {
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
    const own = await mic;
    try {
      await room.connect(access.url, access.token, { autoSubscribe: false });
      await useMicrophone(own);
    } catch (error) {
      room.removeAllListeners();
      await giveUp();
      throw error;
    }
    document.addEventListener("visibilitychange", seen);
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
        return useMicrophone(await microphone());
      },
      async allowSound() {
        await room.startAudio().catch(() => null);
        refused = false;
        change();
      },
      async speak(wanted: Language) {
        await room.localParticipant.setAttributes({ language: wanted });
        language = wanted;
        both();
      },
      sayAgain: (to: string) => send({ kind: "again", to }, to),
      sendAiAway: () => send({ kind: "stop" }),
      noMic: () => noMic,
    };
  }

  return { enter, giveUp, mic };
}
