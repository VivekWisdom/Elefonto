"use client";

import { useEffect, useRef, useState } from "react";
import { alone, Named, Side } from "@/components/alone";
import { LogoMark } from "@/components/logo/logo-mark";
import { ApiError, api, askForSound } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import type { CallLanguage } from "@/lib/call-languages";
import { useClip } from "@/lib/clip";
import { htmlLang, langOf } from "@/lib/languages";
import { type Recording, startRecording } from "@/lib/recorder";
import { CALL_PAGE, MESSAGE_LINK, MESSAGE_PAGE, TEXT_PAGE } from "@/lib/to-them";
import { card, danger, field, hint, primary, secondary } from "@/lib/ui";
import { StopButton } from "./stop-button";

const LONGEST_MS = 28_000; // as on every other recording that is written down
const LONGEST = 300; // letters, as in core/message.py

type Waiting = {
  user_name: string;
  in_voice: boolean;
  /** Or else it was opened as often as it can be. */
  can_open: boolean;
  can_answer: boolean;
  /** What the user wrote, exactly. */
  text?: string;
};
type Understood = { text: string; emergency: boolean; stopped: boolean };
type Answer = "none" | "speaking" | "sending" | "sent";

/** The code sits after the # so that it never reaches a server log. */
const code = () => window.location.hash.slice(1);

/** The link was used as often as it can be, unlike the limit of somebody's day. */
const usedUp = (error: unknown) =>
  error instanceof ApiError && error.status === 429 && error.detail === "link_used_up";

/** For whoever got the message. They need no account, and the link says which language to use. */
export function MessageScreen({ language }: { language: CallLanguage }) {
  const t = MESSAGE_PAGE[language];
  const link = MESSAGE_LINK[language];
  const call = CALL_PAGE[language];
  const clip = useClip();
  const [waiting, setWaiting] = useState<Waiting | null>(null);
  /** Said instead of everything else: there is nothing more to do here. */
  const [over, setOver] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  /** An answer didn't arrive. It may have been a call for help, which nobody has checked. */
  const [unchecked, setUnchecked] = useState(false);
  /** They couldn't hear it today, and may still answer. */
  const [unheard, setUnheard] = useState(false);
  const [answer, setAnswer] = useState<Answer>("none");
  const [understood, setUnderstood] = useState<Understood | null>(null);
  const [typed, setTyped] = useState("");
  const recording = useRef<Recording | null>(null);
  const here = useRef(true);
  const top = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    here.current = true;
    api<Waiting>("/api/messages/open", { method: "POST", json: { code: code() } }).then(
      (found) => active && setWaiting(found),
      (error) => active && setOver(whatHappened(error)),
    );
    return () => {
      active = false;
      here.current = false;
      recording.current?.cancel();
    };
    // Once for each link: opening it again is a new page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const done = Boolean(over) || answer === "sent";
  // The button they pressed is gone, so the keyboard and a screen reader go to what has come instead.
  useEffect(() => {
    if (done) top.current?.focus();
  }, [done]);

  function whatHappened(error: unknown) {
    if (!(error instanceof ApiError)) return t.failed;
    if (error.status === 409 && error.detail === "stopped") return link.stopped;
    return [404, 409, 422].includes(error.status) ? t.expired : t.failed;
  }

  async function listen() {
    setProblem(null);
    try {
      await clip.play(async () => (await askForSound("/api/messages/listen", { code: code() })).url);
    } catch (error) {
      if (error instanceof ApiError && [404, 409].includes(error.status)) {
        setOver(whatHappened(error));
      } else if (usedUp(error)) {
        setWaiting((now) => now && { ...now, can_open: false });
      } else {
        setProblem(t.failed);
        setUnheard(true);
      }
    }
  }

  /** Whatever went wrong with an answer, 112 stands beside it. */
  function notArrived(error: unknown, otherwise = t.failed) {
    setUnchecked(true);
    if (error instanceof ApiError && [404, 409].includes(error.status)) {
      return setOver(whatHappened(error));
    }
    if (usedUp(error)) setWaiting((now) => now && { ...now, can_answer: false });
    setProblem(usedUp(error) ? t.expired : otherwise);
  }

  async function speak() {
    clip.stop(); // or the microphone would hear the message
    setProblem(null);
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      const current = await startRecording();
      // They left while the browser was still asking for the microphone.
      if (!here.current) return current.cancel();
      recording.current = current;
      setAnswer("speaking");
      timer = setTimeout(current.stop, LONGEST_MS);
      const said = await current.done;
      if (!said) return; // they left the page
      setAnswer("sending");
      const response = await fetch("/api/messages/answer", {
        method: "POST",
        body: said,
        headers: { "X-Code": code() },
      });
      if (!response.ok) {
        const found = await response.json().catch(() => null);
        throw new ApiError(response.status, found?.detail, found?.code);
      }
      setUnderstood(await response.json());
      setUnchecked(false);
      setAnswer("sent");
    } catch (error) {
      setAnswer("none");
      const silent = error instanceof ApiError && error.code === "silent";
      if (isMicrophoneDenied(error)) setProblem(call.blocked);
      else notArrived(error, silent ? t.silent : t.failed);
    } finally {
      clearTimeout(timer);
      recording.current = null;
    }
  }

  async function writeBack() {
    setProblem(null);
    setAnswer("sending");
    try {
      const json = { code: code(), text: typed };
      setUnderstood(await api<Understood>("/api/messages/write-back", { method: "POST", json }));
      setUnchecked(false);
      setAnswer("sent");
    } catch (error) {
      setAnswer("none"); // what they typed is still there
      notArrived(error);
    }
  }

  const user = waiting?.user_name ?? "";
  const emergency = understood?.emergency;
  const headline = emergency
    ? call.callNow112
    : understood?.stopped
      ? link.stopped
      : over
        ? over
        : !waiting
          ? null
          : answer === "sent"
            ? t.sent(user)
            : answer === "speaking"
              ? t.speaking
              : clip.state === "playing"
                ? t.listening
                : !waiting.can_open && !waiting.can_answer
                  ? t.expired
                  : t.ready(user);
  const quietNow = over || understood?.stopped || emergency;
  const canHear = waiting?.in_voice && waiting.can_open;
  const mayAnswer =
    waiting?.can_answer && answer !== "sent" && (clip.heard || unheard || !waiting.can_open);

  const said = problem && (
    <p role="alert" className="text-2xl text-danger">
      {problem}
    </p>
  );
  const call112 = (
    <a href="tel:112" className={danger}>
      {call.call112}
    </a>
  );
  const ending = waiting && !quietNow && ["none", "sent"].includes(answer) && (
    <StopButton
      language={language}
      code={code}
      onStopped={() => {
        clip.stop();
        setProblem(null);
        setUnchecked(false);
        setOver(link.stopped);
      }}
    />
  );

  if (waiting && !waiting.in_voice && !quietNow && answer !== "sent") {
    const own = TEXT_PAGE[language];
    return (
      <main
        lang={htmlLang(language)}
        className={`${alone} gap-6 px-6 py-10 wrap-anywhere`}
      >
        {!unchecked && <Named />}
        <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
          <h1 aria-live="polite" className="text-3xl leading-snug font-semibold text-balance">
            {headline}
          </h1>
          {/* Only text, exactly as it was typed: nothing in it becomes a link or a part of the page. */}
          {waiting.text !== undefined && (
            <p lang={langOf(waiting.text)} className={`${card} text-2xl whitespace-pre-wrap lg:bg-background lg:shadow-none`}>
              {waiting.text}
            </p>
          )}
          {!waiting.can_open && waiting.can_answer && <p className="text-2xl">{link.notAgain}</p>}
        </div>
        <Side>
          {said}
          {unchecked && call112}
          {answer === "speaking" ? (
            <button type="button" className={danger} onClick={() => recording.current?.stop()}>
              {t.done}
            </button>
          ) : (
            waiting.can_answer && (
              <form
                className="flex flex-col gap-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  void writeBack();
                }}
              >
                <textarea
                  required
                  rows={2}
                  maxLength={LONGEST}
                  aria-label={own.write}
                  placeholder={own.write}
                  value={typed}
                  readOnly={answer === "sending"}
                  onChange={(event) => setTyped(event.target.value)}
                  className={`${field} field-sizing-content max-h-60 py-3 text-2xl`}
                />
                {typed.trim() ? (
                  <button type="submit" disabled={answer === "sending"} className={primary}>
                    {answer === "sending" ? t.sending : own.send}
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={answer === "sending"}
                    className={`${secondary} min-h-16 text-2xl`}
                    onClick={speak}
                  >
                    {answer === "sending" ? t.sending : t.answer}
                  </button>
                )}
                <p className={hint}>{own.about(user)}</p>
              </form>
            )
          )}
          <div className="mt-auto pt-6 lg:mt-0">{ending}</div>
        </Side>
      </main>
    );
  }

  return (
    <main
      lang={htmlLang(language)}
      className={`${alone} items-center justify-between gap-8 px-6 py-14 text-center wrap-anywhere`}
    >
      {!emergency && !unchecked && <Named mark />}
      <div className="flex flex-1 flex-col justify-center gap-4">
        {!emergency && !unchecked && <LogoMark className="mb-4 size-36 self-center lg:self-start" />}
        <h1
          ref={top}
          tabIndex={-1}
          aria-live="polite"
          className="text-4xl leading-snug font-semibold text-balance outline-none"
        >
          {headline}
        </h1>
        {waiting && !quietNow && answer === "none" && (
          <>
            {!waiting.can_open && waiting.can_answer && <p className="text-2xl">{link.notAgain}</p>}
            {(canHear || mayAnswer) && (
              <p className="text-2xl text-muted">{mayAnswer ? t.answerAbout(user) : t.about(user)}</p>
            )}
          </>
        )}
        {/* What was written down for them, so that they can see it. */}
        {understood && !emergency && !understood.stopped && understood.text !== typed && (
          <p className="text-2xl text-muted">
            {t.youSaid}: {understood.text}
          </p>
        )}
        {said}
      </div>
      <Side>
        {emergency || (over && unchecked) ? (
          call112
        ) : (
          waiting &&
          !quietNow && (
            <div className="flex w-full flex-col gap-4">
              {unchecked && call112}
              {answer === "speaking" ? (
                <button type="button" className={danger} onClick={() => recording.current?.stop()}>
                  {t.done}
                </button>
              ) : (
                <>
                  {mayAnswer && (
                    <button
                      type="button"
                      disabled={answer === "sending"}
                      className={primary}
                      onClick={speak}
                    >
                      {answer === "sending" ? t.sending : t.answer}
                    </button>
                  )}
                  {canHear && (
                    <button
                      type="button"
                      disabled={answer === "sending" || ["loading", "playing"].includes(clip.state)}
                      className={mayAnswer || clip.heard ? `${secondary} min-h-16 text-2xl` : primary}
                      onClick={listen}
                    >
                      {clip.heard ? t.again : t.listen}
                    </button>
                  )}
                  {ending}
                </>
              )}
            </div>
          )
        )}
      </Side>
    </main>
  );
}
