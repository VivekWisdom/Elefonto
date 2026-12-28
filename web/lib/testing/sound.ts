/** A browser's microphone and loudspeaker, as far as `hear-yes.ts` and `elephant-voice.ts` need them. */

export const sound = {
  /** How loud it is at each step. The last one stays. */
  loud: [0] as number[],
  /** Whether the browser lets a meter run without a press. Safari doesn't. */
  runs: true,
  refused: false,
  /** How often the microphone was asked for. */
  opened: 0,
  broken: false,
  open: 0,
  /** How long one sound of his takes, in real milliseconds. */
  plays: 0,
  /** Whether the browser takes his own voice out of the microphone. */
  cancels: true,
};

const FAST = 20;
const real = globalThis.setTimeout;

class Meter {
  state = sound.runs ? "running" : "suspended";
  createMediaStreamSource = () => ({ connect: () => {} });
  createAnalyser = () => ({
    fftSize: 0,
    getFloatTimeDomainData(wave: Float32Array) {
      wave.fill(sound.loud.length > 1 ? sound.loud.shift()! : sound.loud[0]);
    },
  });
  close = async () => {};
}

class Recorder {
  state = "inactive";
  ondataavailable?: (event: { data: Blob }) => void;
  onstop?: () => void;
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["words"]) });
    this.onstop?.();
  }
}

class Reader {
  async decodeAudioData() {
    if (sound.broken) throw new Error("can't read it");
    return { length: 8, numberOfChannels: 1, getChannelData: () => new Float32Array(8) };
  }
}

/** Plays every sound to its end, at once unless `plays` says otherwise. */
class Player {
  src = "";
  paused = true;
  onended?: () => void;
  async play() {
    this.paused = false;
    real(() => {
      if (this.paused) return;
      this.paused = true;
      this.onended?.();
    }, sound.plays);
  }
  pause() {
    this.paused = true;
  }
}

/** Time goes 20 times as fast from here on. */
export function withSound() {
  const page = {
    querySelectorAll: () => [], visibilityState: "visible", activeElement: null, body: {}, addEventListener: () => {}, removeEventListener: () => {} };
  Object.assign(globalThis, {
    AudioContext: Meter,
    OfflineAudioContext: Reader,
    MediaRecorder: Recorder,
    Audio: Player,
    document: page,
    location: { pathname: "/" },
    window: { location: { pathname: "/" }, addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => true },
    setTimeout: (run: () => void, ms = 0) => real(run, ms / FAST),
  });
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  });
  Object.defineProperty(globalThis.navigator, "mediaDevices", {
    configurable: true,
    value: {
      async getUserMedia({ audio }: { audio: { echoCancellation: boolean } }) {
        sound.opened += 1;
        if (sound.refused) throw new DOMException("no", "NotAllowedError");
        sound.open += 1;
        let on = true;
        const stop = () => {
          if (on) sound.open -= 1;
          on = false;
        };
        const track = { stop, getSettings: () => ({ echoCancellation: audio.echoCancellation && sound.cancels }) };
        return { getTracks: () => [track], getAudioTracks: () => [track] };
      },
    },
  });
}

export const wait = (ms: number) => new Promise((done) => real(done, ms));
