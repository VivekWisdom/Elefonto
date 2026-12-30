import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import { type Recording, startRecording } from "@/lib/recorder";
import { useWords } from "./screens";
import { whyItFailed } from "./voice-message";

const LONGEST_MS = 28_000; // the server takes half a minute

/**
 * Words that are said instead of typed. They only come back as text, for the user to read and send
 * themselves: nothing goes to anyone from here, and no copied voice has a part in it. `opening` is
 * while the browser asks for the microphone, so that nobody speaks before it is on.
 */
export function useSpeech(path: string, onWords: (said: string) => void) {
  const words = useWords();
  const [state, setState] = useState<"off" | "opening" | "on" | "writing">("off");
  const [error, setError] = useState<string | null>(null);
  const current = useRef<Recording | null>(null);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      current.current?.cancel();
    };
  }, []);

  async function start() {
    setError(null);
    setState("opening");
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      const recording = await startRecording();
      // They left while the browser was still asking for the microphone.
      if (!here.current) return recording.cancel();
      current.current = recording;
      setState("on");
      timer = setTimeout(recording.stop, LONGEST_MS);
      const clip = await recording.done;
      if (!clip || !here.current) return;
      setState("writing");
      const { text } = await api<{ text: string }>(path, { method: "POST", body: clip });
      if (here.current) onWords(text);
    } catch (reason) {
      setError(isMicrophoneDenied(reason) ? words.record.allowMicrophone : whyItFailed(reason, words, true));
    } finally {
      clearTimeout(timer);
      current.current = null;
      setState("off");
    }
  }

  return { state, error, press: () => (state === "on" ? current.current?.stop() : void start()) };
}
