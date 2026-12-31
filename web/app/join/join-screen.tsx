"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Clock } from "@/app/phone/clock";
import { useRoom } from "@/app/phone/use-room";
import { Now } from "@/app/talk/line";
import { Side } from "@/components/alone";
import { Back } from "@/components/back";
import { Loading } from "@/components/loading";
import { useMe, useWords } from "@/components/screens";
import { SpeakerButton } from "@/components/speaker-button";
import { ApiError } from "@/lib/api";
import { askForMicrophone, type Brought, hangUp, pressJoin, sayTheyTalk, useCallId, useLook } from "@/lib/brought";
import { isMicrophoneDenied } from "@/lib/call";
import { callPage, haveTalked, LOOK_MS, TOGETHER_MS } from "@/lib/phones";
import { danger, primary, secondary } from "@/lib/ui";

type Live = { name: string; person_id: number; help: string | null; brings: Brought | null };

const BACK_MS = 2_500;
const BACK_TRIES = 5; // the server keeps their place for some seconds
const WHO = { is_practice: false, is_sample: false, is_adult: true, connection: "none", has_app: false } as const;

export function JoinScreen() {
  const id = useCallId();
  return id === null ? <Loading /> : <Joined key={id} id={id} />;
}

/** After the press on `/live`: the user waits in the room until the AI has put them through. */
function Joined({ id }: { id: string }) {
  const words = useWords();
  const me = useMe();
  const { bringIn: t, phones, ring } = words;
  const [inside, setInside] = useState(false);
  const [end, setEnd] = useState<"talked" | "no_talk" | null>(null); // as this page knows it
  const [tries, setTries] = useState(BACK_TRIES);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [counted, setCounted] = useState(false);
  const together = useRef(false);
  const pressed = useRef(false);
  const goingOn = useRef(false); // to end it if the user goes to another page
  const { found, failed, again } = useLook<Live>(
    id,
    end ? null : LOOK_MS,
    (now) => now.brings?.state === "over" && !together.current,
  );

  const finish = useCallback((talked: boolean) => {
    goingOn.current = false;
    setInside(false);
    setEnd(talked ? "talked" : "no_talk");
  }, []);
  const { enter, leave, mute, muted, listen, silent, there, since } = useRoom((lost, talked) => {
    setInside(false);
    if (lost) return setTries(BACK_TRIES);
    void hangUp(id).catch(() => null); // the other phone hung up
    finish(talked);
  });

  useEffect(() => {
    together.current = there;
  });
  useEffect(
    () => () => {
      if (goingOn.current) void hangUp(id).catch(() => null);
    },
    [id],
  );

  const state = found?.brings?.state ?? null;
  const name = found?.name ?? "";
  const help = found?.help ?? null;
  const comes = found?.brings?.comes;
  // Not this user's, gone, or one that comes to their phone: `/live` says all there is about it.
  const elsewhere = (failed instanceof ApiError && failed.status < 500) || (found !== null && comes !== "page");

  useEffect(() => {
    if (elsewhere) window.location.replace(`/live#${encodeURIComponent(id)}`);
  }, [elsewhere, id]);
  // While the two talk, it would leave the call. Then it only stands there.
  useEffect(() => {
    if (help && !there) window.location.replace(`/help#${help}`);
  }, [help, there]);

  const goIn = useCallback(async () => {
    if (pressed.current) return;
    pressed.current = true;
    setBusy(true);
    setProblem(null);
    try {
      await askForMicrophone();
      const { url, token } = await pressJoin(id);
      if (!url || !token) throw new Error("no room for this call");
      await enter({ url, token }, true);
      goingOn.current = true;
      setInside(true);
    } catch (error) {
      if (isMicrophoneDenied(error)) {
        setTries(0); // asking again by itself wouldn't help
        setProblem(ring.allowMicrophone);
      } else if (!(error instanceof ApiError && error.status === 409)) {
        setProblem(ring.couldntJoin);
      }
    } finally {
      pressed.current = false;
      setBusy(false);
      again();
    }
  }, [id, enter, again, ring]);

  // They have pressed already, on the page before or before this one was loaded again.
  const begun = state === "pressed" || state === "connecting" || state === "talking";
  const goesIn = useRef(goIn);
  useEffect(() => {
    goesIn.current = goIn;
  });
  const outside = begun && !inside && !busy && !help && tries > 0;
  useEffect(() => {
    if (!outside) return;
    const timer = setTimeout(
      () => {
        setTries((left) => left - 1);
        void goesIn.current();
      },
      tries === BACK_TRIES ? 0 : BACK_MS,
    );
    return () => clearTimeout(timer);
  }, [outside, tries]);

  // Never cut off two who are talking, whatever the server makes of a page that was asleep.
  const over = state === "over" && !there;
  useEffect(() => {
    if (!over) return;
    goingOn.current = false;
    leave();
  }, [over, leave]);

  // Only this page knows who is in the room. Said again until it was heard.
  useEffect(() => {
    if (!there || counted) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const say = () =>
      sayTheyTalk(id).then(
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
  }, [there, counted, id]);

  function stop() {
    const talked = haveTalked(since) || state === "talking" || counted;
    goingOn.current = false;
    leave();
    void hangUp(id).catch(() => null);
    finish(talked);
  }

  if (!found?.brings || elsewhere || (help && !there)) return <Loading />;

  const alert = problem && (
    <p role="alert" className="text-xl text-danger">
      {problem}
    </p>
  );
  const back = (
    <Back to="/" center>
      {ring.backToToday}
    </Back>
  );

  if (end || over) {
    const free = end !== "talked" && found.brings.was_free;
    return (
      <>
        <Now
          logo={end === "talked" ? "together" : "calm"}
          what={end === "talked" ? ring.youTalked(name) : free ? t.wasFree(name) : ring.ended}
          more={free ? t.overText : undefined}
        />
        <Side>
          <div className="flex flex-col gap-4">
            {free && (
              <Link href={callPage({ ...WHO, id: found.person_id }, me)} className={primary}>
                {ring.callNow}
              </Link>
            )}
            {back}
          </div>
        </Side>
      </>
    );
  }

  if (!begun && !there) {
    // Not pressed yet, or so long ago that the server no longer counts it.
    const free = state === "free";
    return (
      <>
        <Now logo="company" what={free ? t.isFree(name) : words.live.title(name)} />
        <Side>
          <div className="flex flex-col gap-4">
            {alert}
            {free && (
              <button type="button" disabled={busy} className={primary} onClick={() => void goIn()}>
                {busy ? words.oneMoment : t.join}
              </button>
            )}
            {back}
          </div>
        </Side>
      </>
    );
  }

  return (
    <>
      <Now
        help={Boolean(help)}
        logo={there ? "together" : state === "pressed" ? "company" : "together"}
        what={there ? ring.talking(name) : phones.connecting}
        more={there ? undefined : t.pressedPage}
      >
        {there && since !== null && <Clock since={since} />}
        {there && muted && (
          <p role="status" className="text-xl font-semibold">
            {phones.muted}
          </p>
        )}
      </Now>
      <Side>
        <div className="flex flex-col gap-4">
          {help && (
            <p role="alert" className="text-xl font-semibold text-danger">
              {words.today.mayNeedHelp(name)}
            </p>
          )}
          {alert}
          {!inside && !there && (
            <button type="button" disabled={busy} className={primary} onClick={() => void goIn()}>
              {busy ? words.oneMoment : phones.goBack}
            </button>
          )}
          {there && silent && (
            <button type="button" className={primary} onClick={listen}>
              {phones.goBack}
            </button>
          )}
          {there && (
            <button type="button" aria-pressed={muted} className={secondary} onClick={() => void mute(!muted)}>
              {muted ? phones.unmute : phones.mute}
            </button>
          )}
          {there && <SpeakerButton />}
          <button type="button" className={danger} onClick={stop}>
            {phones.hangUp}
          </button>
        </div>
      </Side>
    </>
  );
}
