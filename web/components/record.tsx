"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, explain } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import { goOnHere } from "@/lib/focus";
import { type Recording, startRecording } from "@/lib/recorder";
import { danger, primary, quiet, secondary } from "@/lib/ui";
import { useWords } from "./screens";

type Props = {
  seconds: number;
  start: string;
  save: string;
  saving: string;
  /** Send the clip. A rejection is shown, and the clip can be recorded again. */
  onSave: (clip: Blob) => Promise<void>;
  onCancel?: () => void;
  /** Send it as soon as they stop, for words that are shown before anything is saved. */
  atOnce?: boolean;
  /** Where another button matters more. */
  calm?: boolean;
  /** Goes on without a recording. It is the main button once the microphone was refused or is missing. */
  without?: () => void;
  /** At the press, before the microphone is asked for. */
  onStart?: () => void;
  /** The press that opened this was the one on a microphone, so it begins by itself. */
  now?: boolean;
};

/** Record, listen back, then save. Without `atOnce`, nothing leaves the browser before Save. */
export function Record({
  seconds,
  start,
  save,
  saving,
  onSave,
  onCancel,
  atOnce,
  calm,
  onStart,
  without,
  now,
}: Props) {
  const t = useWords();
  const [left, setLeft] = useState<number | null>(null);
  const [clip, setClip] = useState<{ blob: Blob; url: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stuck, setStuck] = useState(false);
  const recording = useRef<Recording | null>(null);

  const here = useRef(true);
  const main = useRef<HTMLButtonElement>(null);
  const recorded = useRef(false);
  const begins = useRef(now);

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      recording.current?.cancel();
    };
  }, []);

  // The Stop button is gone after a recording, so a keyboard goes on at the main button, unless the
  // page has moved it elsewhere.
  useEffect(() => {
    if (busy || !recorded.current) return;
    recorded.current = false;
    if (document.activeElement === document.body) main.current?.focus();
  }, [busy]);

  // Once only, however often the page draws it.
  useEffect(() => {
    if (!begins.current) return;
    begins.current = false;
    void record();
  });

  async function record() {
    let said: Blob | null = null;
    onStart?.();
    setError(null);
    setStuck(false);
    if (clip) URL.revokeObjectURL(clip.url);
    setClip(null);
    setBusy(true);
    let timer: ReturnType<typeof setInterval> | undefined;
    let began = false;
    try {
      const current = await startRecording();
      // They left while the browser was still asking for the microphone.
      if (!here.current) return current.cancel();
      recording.current = current;
      began = true;
      recorded.current = true;
      const started = Date.now();
      setLeft(seconds);
      timer = setInterval(() => {
        const remaining = seconds - (Date.now() - started) / 1000;
        if (remaining <= 0) current.stop();
        else setLeft(Math.ceil(remaining));
      }, 200);
      const blob = await current.done;
      if (atOnce) said = blob;
      else if (blob) setClip({ blob, url: URL.createObjectURL(blob) });
    } catch (reason) {
      setStuck(true);
      if (without && !began) setError(t.setupSound.noMicrophone);
      else setError(isMicrophoneDenied(reason) ? t.record.allowMicrophone : t.record.failed);
    } finally {
      clearInterval(timer);
      recording.current = null;
      setLeft(null);
      setBusy(false);
    }
    if (said) await send(said);
  }

  async function send(blob: Blob) {
    setBusy(true);
    setError(null);
    try {
      await onSave(blob);
    } catch (reason) {
      setError(explain(reason, t.record.didntSave, t));
      // There are new words to read, so this clip can't be sent again.
      if (reason instanceof ApiError && reason.code === "no_consent") setClip(null);
    } finally {
      setBusy(false);
    }
  }

  if (left !== null) {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-5xl font-semibold text-danger tabular-nums" aria-live="off">
          {left.toLocaleString(t.locale)}
        </p>
        <button
          ref={goOnHere}
          type="button"
          onClick={() => recording.current?.stop()}
          className={danger}
        >
          {t.record.stop}
        </button>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      {clip && (
        <audio controls src={clip.url} className="w-full" aria-label={t.record.yours} />
      )}
      {error && (
        <p role="alert" className={`text-xl ${without && stuck ? "" : "text-danger"}`}>
          {error}
        </p>
      )}
      {clip && (
        <button
          ref={main}
          type="button"
          onClick={() => send(clip.blob)}
          disabled={busy}
          className={primary}
        >
          {busy ? saving : save}
        </button>
      )}
      {without && stuck && (
        <button type="button" onClick={without} className={primary}>
          {t.setupSound.without}
        </button>
      )}
      <button
        ref={clip ? undefined : main}
        type="button"
        onClick={record}
        disabled={busy}
        className={clip || calm || (without && stuck) ? secondary : primary}
      >
        {clip ? t.record.again : atOnce && busy ? saving : start}
      </button>
      {onCancel && (
        <button type="button" onClick={onCancel} disabled={busy} className={quiet}>
          {t.cancel}
        </button>
      )}
    </div>
  );
}
