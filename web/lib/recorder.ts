import { hush } from "./elephant-voice.ts";

const SAMPLE_RATE = 24_000;

/** 16-bit mono WAV, the format Sarvam recommends for cloning. */
function toWav(samples: Float32Array) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at: number, value: string) =>
    [...value].forEach((char, i) => view.setUint8(at + i, char.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, SAMPLE_RATE, true);
  view.setUint32(28, SAMPLE_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) =>
    view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 0x7fff, true),
  );
  return new Blob([view], { type: "audio/wav" });
}

async function convert(recorded: Blob, from = 0) {
  // A context at this rate resamples while decoding.
  const context = new OfflineAudioContext(1, 1, SAMPLE_RATE);
  const audio = await context.decodeAudioData(await recorded.arrayBuffer());
  const mixed = new Float32Array(audio.length);
  for (let channel = 0; channel < audio.numberOfChannels; channel++) {
    audio.getChannelData(channel).forEach((sample, i) => {
      mixed[i] += sample / audio.numberOfChannels;
    });
  }
  return toWav(from ? mixed.subarray(Math.floor(from * SAMPLE_RATE)) : mixed);
}

export type Recording = {
  stop: () => void;
  cancel: () => void;
  done: Promise<Blob | null>;
  stream: MediaStream;
  /** Leave out what came before now, except for the last `seconds`. */
  keepFrom: (seconds: number) => void;
};

/**
 * Start recording. `done` gives a WAV once stopped, or null if cancelled. `overHim`: he may go on
 * speaking, and the browser takes his voice out of the recording as well as it can.
 */
export async function startRecording({ overHim = false } = {}): Promise<Recording> {
  if (!overHim) hush(); // before the microphone is on, or it would record him
  // The browser's voice processing would end up in the clone. Sarvam removes noise itself.
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: overHim, noiseSuppression: false, autoGainControl: false },
  });
  const recorder = new MediaRecorder(stream);
  const parts: Blob[] = [];
  let cancelled = false;
  let [started, from] = [Date.now(), 0];
  recorder.ondataavailable = (event) => parts.push(event.data);
  const stopped = new Promise<void>((resolve) => {
    recorder.onstop = () => resolve();
  });
  recorder.start();
  started = Date.now();
  const stop = () => {
    if (recorder.state !== "inactive") recorder.stop();
    stream.getTracks().forEach((track) => track.stop());
  };
  return {
    stop,
    cancel: () => {
      cancelled = true;
      stop();
    },
    done: stopped.then(() => (cancelled ? null : convert(new Blob(parts), from))),
    stream,
    keepFrom: (seconds) => {
      from = Math.max(0, (Date.now() - started) / 1000 - seconds);
    },
  };
}
