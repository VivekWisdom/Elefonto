"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Now } from "@/app/talk/line";
import { Side } from "@/components/alone";
import { Back } from "@/components/back";
import { YesOrNo } from "@/components/did-you-talk";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { Loading } from "@/components/loading";
import { OnTheLineNow, OnTheLineSaid, useOnTheLine } from "@/components/on-the-line";
import { OurTime } from "@/components/our-time";
import { useWords } from "@/components/screens";
import { ApiError, api, limitReached } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import type { LogoState } from "@/lib/logo-motion";
import { notNow } from "@/lib/not-now";
import type { Person } from "@/lib/people";
import {
  begun,
  haveTalked,
  isByPhone,
  keepTogether,
  keptTogether,
  lasted,
  LOOK_HIDDEN_MS,
  LOOK_MS,
  type Now as State,
  type PhoneOutcome,
  TOGETHER_MS,
  type Together,
  type Ways,
  whyNoPhone,
} from "@/lib/phones";
import { danger, primary, quiet, secondary } from "@/lib/ui";
import { NoPhone } from "./no-phone";
import { useRoom } from "./use-room";

/** The server keeps their place for some seconds, then it hangs up on the other one too. */
const BACK_MS = 2_500;
const BACK_TRIES = 5;

const at = (id: string) => `/api/together/${encodeURIComponent(id)}`;

type Phase =
  | "start"
  | "unusual" // outside the times that suit them
  | "found" // this page was loaded again while a call went on
  | "live"
  | "lost" // the line of this page broke, and the call may still go on
  | "over";
/** What the server says of the end, or what only this page knows. */
type End = PhoneOutcome | "gave_up" | null;

type Props = {
  person: Person;
  /** Null while a call goes on and nobody has asked yet. */
  ways: Ways | null;
  onBegin: () => void;
  onChange: () => void;
};

/**
 * Their ordinary phone rings, an AI there asks whether they can talk now, and puts them through to this
 * page, which waits in a room. Or to the user's own phone, and then there is no room.
 */
export function PhoneCall({ person, ways, onBegin, onChange }: Props) {
  const words = useWords();
  const { ring, phones: t, timed } = words;
  const { name } = person;
  const [call, setCall] = useState<Together | null>(() => keptTogether(person.id));
  const [phase, setPhase] = useState<Phase>(call ? (call.token ? "found" : "live") : "start");
  const [state, setState] = useState<State["state"] | null>(call && !call.token ? "ringing" : null);
  const [end, setEnd] = useState<End>(null);
  const [refused, setRefused] = useState<string | null>(null);
  const [agreed, setAgreed] = useState(false); // to ring outside their times
  const [toPhone, setToPhone] = useState(false); // of the last press
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [counted, setCounted] = useState(false); // the server knows that they talked
  const pressed = useRef(false);
  const line = useOnTheLine();
  const [alert, setAlert] = useState<string | null>(null);
  // The server says it of this call by itself, also to someone without a number of their own.
  const onThisCall = alert && !line.help.some((one) => one.help === alert);
  const needHelp = onThisCall ? [{ id: alert, name: person.name, help: alert }, ...line.help] : line.help;
  const goingOn = useRef<Together | null>(call); // to end it if the user goes to another page

  /** Nothing goes on here any more. */
  const finish = useCallback((how: End) => {
    goingOn.current = null;
    keepTogether(null);
    setEnd(how);
    setPhase("over");
  }, []);

  const { enter, leave, mute, muted, listen, silent, there, since } = useRoom((lost, talked) => {
    if (lost) return setPhase("lost");
    // The other phone hung up.
    if (call) void api(at(call.id), { method: "DELETE" }).catch(() => null);
    finish(talked ? "talked" : "no_talk");
  });
  const together = useRef(there);
  useEffect(() => {
    together.current = there;
  });

  // Another page: the call here ends. Not when the browser loads this one again, and not a call on the
  // user's own phone, which needs no page.
  useEffect(
    () => () => {
      const left = goingOn.current;
      if (!left?.token) return;
      goingOn.current = null;
      keepTogether(null);
      void api(at(left.id), { method: "DELETE" }).catch(() => null);
    },
    [],
  );

  // Where the call stands. One question at a time, or a late answer would undo a newer one. Hidden, the
  // page still says now and then that somebody is here: without a word the server takes them for gone.
  const looks = call !== null && phase !== "start" && phase !== "unusual" && phase !== "over";
  useEffect(() => {
    if (!looks) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const look = async () => {
      clearTimeout(timer);
      try {
        const now = await api<State>(at(call.id));
        if (!active) return;
        if (now.help) setAlert(now.help);
        // Never cut off two who are talking, whatever the server makes of a page that was asleep.
        if (now.state === "ended" && !together.current) {
          leave();
          return finish(now.outcome);
        }
        // Loaded again before anything rang: that press is over, and a new one rings.
        if (now.state === "waiting" && phase === "found") {
          void api(at(call.id), { method: "DELETE" }).catch(() => null);
          goingOn.current = null;
          keepTogether(null);
          setCall(null);
          return setPhase("start");
        }
        setState(now.state);
      } catch (reason) {
        if (active && reason instanceof ApiError && reason.status === 404) {
          leave();
          return finish(null);
        }
        // A missed look is harmless. The next one catches up.
      }
      if (active) timer = setTimeout(look, document.hidden ? LOOK_HIDDEN_MS : LOOK_MS);
    };
    const seen = () => {
      if (!document.hidden) void look();
    };
    void look();
    document.addEventListener("visibilitychange", seen);
    return () => {
      active = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", seen);
    };
  }, [looks, call, phase, finish, leave]);

  // From here on it is a talk. The page says so, because only it knows who is in the room.
  useEffect(() => {
    if (!there || counted || !call) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    // Said again until it was heard, but never while an answer is still to come.
    const say = () =>
      api(`${at(call.id)}/talked`, { method: "POST" }).then(
        () => active && setCounted(true),
        () => {
          if (active) timer = setTimeout(say, TOGETHER_MS);
        },
      );
    timer = setTimeout(say, TOGETHER_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [there, counted, call]);

  async function start(confirmed: boolean, onMine: boolean) {
    if (pressed.current) return; // twice at once is one press, so nothing can ring twice
    pressed.current = true;
    setBusy(true);
    setError(null);
    setRefused(null);
    setToPhone(onMine);
    let made: Together | null = null;
    try {
      if (!onMine) {
        // Asked for before anything rings, so nobody is put through into silence.
        const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
        microphone.getTracks().forEach((track) => track.stop());
      }
      const json = { confirmed, to_phone: onMine };
      const path = `/api/people/${person.id}/together`;
      made = begun(person.id, await api<Together>(path, { method: "POST", json }));
      onBegin();
      goingOn.current = made;
      if (made.url && made.token) await enter({ url: made.url, token: made.token });
      keepTogether(made); // before it rings, so that a page that is loaded again finds it
      await ringOnce(made);
      setCall(made);
      setCounted(false);
      setEnd(null);
      setAlert(null);
      setState("ringing");
      setPhase("live");
    } catch (reason) {
      if (made) {
        goingOn.current = null;
        keepTogether(null);
        setPhase("start");
        leave();
        void api(at(made.id), { method: "DELETE" }).catch(() => null);
      }
      failed(reason);
    } finally {
      pressed.current = false;
      setBusy(false);
    }
  }

  /** One press, one ring. Without an answer it may be ringing, so it is never sent again: from then on
   * the server is only asked where the call stands. */
  async function ringOnce(made: Together) {
    try {
      await api(`${at(made.id)}/ring`, { method: "POST" });
    } catch (reason) {
      if (reason instanceof ApiError) throw reason;
    }
  }

  function failed(reason: unknown) {
    if (isMicrophoneDenied(reason)) return setError(ring.allowMicrophone);
    const limit = limitReached(reason, words);
    if (limit) return setError(limit);
    const detail = reason instanceof ApiError ? reason.detail : null;
    if (detail === "outside_their_times") return setPhase("unusual");
    if (detail === "has_account") return onChange(); // the server then names the other way
    if (whyNoPhone(detail, name, words)) {
      setPhase("start");
      return setRefused(String(detail));
    }
    setError(reason instanceof ApiError && reason.status === 502 ? timed.failed : ring.didntStart);
  }

  /** Whether the page is in the room again. `quietly`: by itself, and it tries once more. */
  async function goBack(quietly = false): Promise<boolean> {
    if (!call?.url || !call.token || pressed.current) return false;
    pressed.current = true;
    setBusy(true);
    setError(null);
    try {
      await enter({ url: call.url, token: call.token }, true);
      setPhase("live");
      return true;
    } catch (reason) {
      if (!quietly) setError(isMicrophoneDenied(reason) ? ring.allowMicrophone : ring.couldntJoin);
      return false;
    } finally {
      pressed.current = false;
      setBusy(false);
    }
  }
  const comeBack = useRef(goBack);
  useEffect(() => {
    comeBack.current = goBack;
  });
  // There is little time, so it doesn't wait for a press. This rings nobody: it is the same call.
  const outside = phase === "lost" || (phase === "found" && state !== null);
  useEffect(() => {
    if (!outside) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const again = async (left: number) => {
      if (await comeBack.current(left > 0)) return;
      if (active && left > 0) timer = setTimeout(() => void again(left - 1), BACK_MS);
    };
    timer = setTimeout(() => void again(BACK_TRIES), 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [outside]);

  function hangUp() {
    const talked = haveTalked(since) || state === "talking";
    leave();
    if (call) void api(at(call.id), { method: "DELETE" }).catch(() => null);
    // The user's own phone may ring already, or be talking: this page can't end that.
    const handedOver = !call?.token && state === "coming";
    finish(talked ? "talked" : handedOver ? "unknown" : "gave_up");
  }

  const press = (onMine: boolean) => {
    if (person.suits_now === false && !agreed) {
      setToPhone(onMine);
      return setPhase("unusual");
    }
    void start(agreed, onMine);
  };

  const problem = error && (
    <p role="alert" className="text-xl text-danger">
      {error}
    </p>
  );
  const back = (
    <Back to="/" center>
      {ring.backToToday}
    </Back>
  );
  const byLink = (look: string) => (
    <Link href={`/ring?person=${person.id}&link=1`} className={look}>
      {words.account.linkInstead}
    </Link>
  );
  // Someone who may need help is never waited for. While the two talk, the line would leave the call.
  const help = (
    <>
      <OnTheLineSaid help={needHelp} on={[]} />
      {there ? (
        needHelp.map((one) => (
          <p key={one.id} className="text-xl font-semibold text-danger">
            {words.today.mayNeedHelp(one.name)}
          </p>
        ))
      ) : (
        <OnTheLineNow people={needHelp} />
      )}
    </>
  );

  if (phase === "start" || phase === "unusual") {
    const reason = refused ?? (ways?.way === "link" ? (ways.cannot ?? "") : null);
    if (reason !== null) {
      return (
        <NoPhone
          person={person}
          reason={reason}
          onChange={() => {
            setRefused(null);
            onChange();
          }}
        />
      );
    }
    const left = ways?.minutes_left ?? null;
    const other = ways?.others.filter(isByPhone) ?? [];
    return (
      <>
        <Now
          logo="hello"
          what={phase === "start" ? ring.call(name) : ring.callAnyway(name)}
          more={phase === "start" ? t.about : notNow(person, words)}
        >
          {phase === "start" && left !== null && (
            <p className="text-xl font-semibold">{t.minutesLeft(left.toLocaleString(words.locale))}</p>
          )}
        </Now>
        <Side>
          <Foot>
            {problem}
            <button
              type="button"
              disabled={busy}
              className={primary}
              onClick={() => {
                if (phase === "start") return press(false);
                setAgreed(true);
                void start(true, toPhone);
              }}
            >
              {busy ? words.oneMoment : ring.callNow}
            </button>
          </Foot>
          <div className="-mt-4 flex flex-col gap-4">
            {phase === "start" && ways?.own_phone && (
              <button type="button" disabled={busy} className={secondary} onClick={() => press(true)}>
                {t.onMine}
              </button>
            )}
            {phase === "start" && (
              <div className="text-left">
                <Fold title={t.others}>
                  {other.map((way) => (
                    <Link key={way} href={`/ring?person=${person.id}&by=${way}`} className={secondary}>
                      {way === "whatsapp" ? t.onWhatsapp : t.onTheirPhone}
                    </Link>
                  ))}
                  {byLink(secondary)}
                </Fold>
              </div>
            )}
            {back}
          </div>
        </Side>
      </>
    );
  }

  if (phase === "found" || phase === "lost") {
    if (phase === "found" && state === null) return <Loading />; // it may be over
    return (
      <>
        <Now
          help={needHelp.length > 0}
          logo="together"
          what={phase === "found" ? t.stillOn(name) : t.lost}
          more={phase === "lost" ? t.lostText : undefined}
        />
        <Side>
          <div className="flex flex-col gap-4">
            {help}
            {problem}
            <button type="button" disabled={busy} className={primary} onClick={() => void goBack()}>
              {busy ? words.oneMoment : t.goBack}
            </button>
            <button type="button" disabled={busy} className={secondary} onClick={hangUp}>
              {t.hangUp}
            </button>
          </div>
        </Side>
      </>
    );
  }

  if (phase === "live") {
    const onMine = !call?.token;
    const [logo, what, more] = where(there ? "talking" : (state ?? "ringing"), onMine);
    return (
      <>
        <Now help={needHelp.length > 0} logo={logo} what={what} more={more}>
          {there && since !== null && <Clock since={since} />}
          {there && muted && (
            <p role="status" className="text-xl font-semibold">
              {t.muted}
            </p>
          )}
        </Now>
        <Side>
          <div className="flex flex-col gap-4">
            {help}
            {problem}
            {there && silent && (
              <button type="button" className={primary} onClick={listen}>
                {t.goBack}
              </button>
            )}
            {there && (
              <button type="button" aria-pressed={muted} className={secondary} onClick={() => void mute(!muted)}>
                {muted ? t.unmute : t.mute}
              </button>
            )}
            {!(onMine && state === "talking") && (
              <button type="button" className={danger} onClick={hangUp}>
                {t.hangUp}
              </button>
            )}
            {onMine && back}
          </div>
        </Side>
      </>
    );
  }

  const [title, more] = ending(end);
  const said = end === "message" || end === "no_talk";
  return (
    <>
      <Now
        help={needHelp.length > 0}
        logo={end === "talked" ? "together" : end === "message" ? "goodbye" : "calm"}
        what={title}
        more={more}
      />
      <Side>
        <div className="flex flex-col gap-4">
          {help}
          {problem}
          {end === "talked" && (
            <div className="text-left">
              <OurTime person={person} />
            </div>
          )}
          {end === "unknown" && call && (
            <YesOrNo id={call.id} main onSaid={(talked) => setEnd(talked ? "talked" : "no_talk")} />
          )}
          {said && (
            <Link href={`/people/${person.id}`} className={primary}>
              {words.setupReady.see(name)}
            </Link>
          )}
          {end !== "talked" && end !== "unknown" && (
            <>
              {!said && (
                <button type="button" disabled={busy} className={primary} onClick={() => press(toPhone)}>
                  {busy ? words.oneMoment : ring.ringAgain}
                </button>
              )}
              {byLink(said ? quiet : secondary)}
            </>
          )}
          {back}
        </div>
      </Side>
    </>
  );

  function where(now: State["state"], onMine: boolean): [LogoState, string, string?] {
    switch (now) {
      case "asking":
        return ["company", timed.connected, onMine ? `${t.asking} ${t.yourPhone}` : t.asking];
      case "coming":
        return ["together", onMine ? t.yourPhoneRings : t.connecting, onMine ? t.pickUp : undefined];
      case "talking":
        return ["together", ring.talking(name), onMine ? t.hangUpThere : undefined];
      default:
        return ["ringing", ring.phoneRinging, onMine ? t.yourPhone : t.waitHere];
    }
  }

  function ending(how: End): [string, string?] {
    switch (how) {
      case "talked":
        return [ring.youTalked(name)];
      case "unknown":
        return [words.today.didYouTalk(name)];
      case "message":
        return [t.message, t.messageSoon(name)];
      case "no_answer":
        return [timed.no_answer];
      case "busy":
        return [timed.busy];
      case "failed":
        return [timed.failed];
      case "no_talk":
        return [t.didntTalk, t.didntTalkText(name)];
      case "gave_up":
        return [t.gaveUp, t.gaveUpText];
      default:
        return [ring.ended];
    }
  }
}

/** How long the two have been talking. Not read aloud, or it would talk over them. */
function Clock({ since }: { since: number }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <p aria-hidden className="text-3xl font-semibold text-muted tabular-nums">
      {lasted(now - since)}
    </p>
  );
}
