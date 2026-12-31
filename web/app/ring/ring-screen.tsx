"use client";

import type { Room } from "livekit-client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { alone, Named, Side } from "@/components/alone";
import { Back } from "@/components/back";
import { AnswerHint, PracticeLanguage, usePracticeLanguage } from "@/components/call-language";
import { Chevron } from "@/components/chevron";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { LogoMark } from "@/components/logo/logo-mark";
import { Wordmark } from "@/components/logo/wordmark";
import { Marked } from "@/components/marked";
import { KeepMoment } from "@/components/keep-moment";
import { AskThem, TheirAnswer, useOwnQuestion } from "@/components/one-question";
import { OurTime } from "@/components/our-time";
import { MoreWays } from "@/components/practice/more-ways";
import { PracticeCall } from "@/components/practice/practice-call";
import { useInPhoneApp } from "@/components/phone-app";
import { useWords } from "@/components/screens";
import { SpeakerButton } from "@/components/speaker-button";
import { TheirVoice } from "@/components/their-voice";
import { mayTranslate, TranslateTick } from "@/components/translate-tick";
import { TryLink } from "@/components/try-link";
import { ApiError, api, useLoad, whyFull } from "@/lib/api";
import type { NoLive } from "@/lib/practice/instead";
import { askAgainAfter } from "@/lib/asking";
import { type CallStatus, isMicrophoneDenied, joinCall, talkWithoutAi } from "@/lib/call";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang, langOf } from "@/lib/languages";
import type { LogoState } from "@/lib/logo-motion";
import { type Me, openingFor, type Person, type Refusal, type Style } from "@/lib/people";
import { notNow } from "@/lib/not-now";
import {
  type ByPhone,
  keepDialled,
  keptDialled,
  ordinaryPage,
  ringsApp,
  ringsPhone,
  type Ways,
  whyNoPhone,
} from "@/lib/phones";
import { type Asked, moved, questionNow } from "@/lib/questions";
import { openFromApp } from "@/lib/their-side";
import { messageWithLink } from "@/lib/to-them";
import { dateIn, ownZone } from "@/lib/times";
import { chip, danger, hint, primary, quiet, secondary } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { isBefore, phoneText, stopRinging, useDial } from "./by-phone";
import { keepInAddress, useInFront, useOwnCall, useRangOut } from "./own-call";
import { RecapView } from "./recap";
import { SendLink } from "./send-link";

type Call = {
  id: string;
  host_key: string;
  person: string;
  language: CallLanguage;
  rings: boolean;
  /** An AI actor plays the practice person. */
  actor?: boolean;
};

/** How the practice person is rung: recorded, live with an AI actor, or with the user on both sides. */
export type Way = "recorded" | "live" | "both";

// As long as the phone app rings: RING_LASTS in api/phone.py.
const RING_MS = 60_000;
// Something said during the AI's goodbye can still change the outcome. In an emergency the line opens
// for the user only after the words about 112.
const LAST_WORDS_MS = 40_000;
// The website may be online before the worker that plays the made-up Mammi, and that one can be older,
// down or without its key. One that knows her says so within about three seconds. Then it can still take
// ten and more to make her first lines in this language.
const SOMEONE_THERE_MS = 10_000;
const MAMMI_MS = 30_000;
const WAITING: CallStatus = { state: "waiting" };
const OUTSIDE_THEIR_TIMES = "outside_their_times";

const JOIN_SECONDS = 25;

async function allowMicrophone() {
  const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  microphone.getTracks().forEach((track) => track.stop());
}

/** The elephant is the AI, so it leaves the logo only once the AI has left the call. */
/** Something was said on both sides, whatever came of it. */
function wasACall(outcome: CallStatus["outcome"]) {
  return Boolean(outcome) && !["no_answer", "failed", "hung_up"].includes(outcome ?? "");
}

function logoFor({ state, outcome }: CallStatus, aiHere: boolean): LogoState {
  switch (state) {
    case "waiting":
    case "ringing":
      return "ringing";
    case "ready":
      return "calm";
    case "opening":
      return "hello";
    case "checking_me":
      return "join";
    case "connected":
      return aiHere ? "company" : "together";
    case "ended":
      return outcome === "connected" || outcome === "companion" ? "goodbye" : "calm";
    default:
      return "company";
  }
}

/** `introducing` says which voice the AI opens in. */
function describe(
  { state, outcome, note }: CallStatus,
  person: string,
  introducing: string,
  { ring: t, help: { open: stillThere } }: Words,
): [string, string?] {
  if (state === "help") return [t.emergency(person), stillThere];
  if (state === "connected" && outcome === "emergency") return [t.emergency(person)];
  if (state === "ended") {
    switch (outcome) {
      case "emergency":
        return [t.emergency(person), t.emergencyText];
      case "stopped":
        return [t.stopped(person), t.stoppedText];
      case "busy":
        return [t.busy(person), note ? t.betterTime(note) : undefined];
      case "missed":
        return [t.missed(person), t.missedText(person)];
      case "wrong_person":
        return [t.wrongPerson(person), t.wrongPersonText];
      case "no_answer":
        return [t.saidNothing(person)];
      case "failed":
        return [t.broke, t.brokeText];
      case "connected":
        return [t.youTalked(person)];
      case "companion":
        return [t.talkedToAi(person)];
      default:
        return [t.ended];
    }
  }
  const text: Partial<Record<CallStatus["state"], [string, string?]>> = {
    waiting: [t.waiting(person)],
    opening: [t.answered(person), introducing],
    checking_them: [t.answered(person), t.askingIfFree],
    companion: [t.withAi(person), t.stillJoin],
    wrap_up: [t.busy(person), t.askingForTime],
    connected: [t.talking(person)],
    translating: [t.talking(person)],
  };
  return text[state] ?? [""];
}

/** With nobody named, it calls the practice person. */
export function RingScreen({
  personId,
  inSetup,
  byLink,
  by = null,
  way: firstWay,
}: {
  personId: string | null;
  inSetup: boolean;
  /** They chose the link for someone who has an account too. */
  byLink: boolean;
  /** Their phone rings for it, through our own line or on WhatsApp. No link is sent. */
  by?: ByPhone | null;
  /** Only for the practice person. */
  way: Way;
}) {
  const router = useRouter();
  const words = useWords();
  const inApp = useInPhoneApp();
  const t = words.ring;
  const { data: people, failed, reload } = useLoad<Person[]>("/api/people");
  const { data: me, failed: noMe, reload: reloadMe } = useLoad<Me>("/api/me");
  // Whose call it is, if the address spoke of one that was there already.
  const [foundFor, setFoundFor] = useState<number | null>(null);
  const person = people?.find((one) =>
    foundFor !== null ? one.id === foundFor : personId ? String(one.id) === personId : one.is_practice,
  );
  const [chosenWay, setWay] = useState(firstWay);
  const [full, setFull] = useState<NoLive | null>(null); // there is no live call right now
  const way = !person?.is_practice || (chosenWay === "live" && !me?.mammi_can_answer) ? "both" : chosenWay;
  const [picked, setPicked] = useState<Style | null>(null);
  const reloadAll = useCallback(() => {
    reload();
    reloadMe();
  }, [reload, reloadMe]);
  // This page was loaded again after their phone had rung for it: the call goes on.
  const [kept] = useState(() => (by && personId ? keptDialled(Number(personId)) : null));
  const [call, setCall] = useState<Call | null>(() => kept && { ...kept, rings: false });
  const [status, setStatus] = useState<CallStatus>(kept ? { state: "ringing" } : WAITING);
  const found = useOwnCall(!kept, (one) => {
    setFoundFor(one.person_id);
    setWay("both"); // for the practice person: the recorded call is another page
    setStatus(one.status);
    setCall({ ...one, rings: false });
  });
  const [inRoom, setInRoom] = useState(false); // here, and not in another tab or before a reload
  const [busy, setBusy] = useState(false);
  const [staysOff, setStaysOff] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [rangOut, setRangOut] = useState(false);
  const [aiHere, setAiHere] = useState(true);
  const [seenMammi, setSeenMammi] = useState(false); // in this call
  const [caption, setCaption] = useState<string | null>(null);
  const [theySpeak, setTheySpeak] = useState(false);
  const [refused, setRefused] = useState<Refusal | null>(null);
  const [confirming, setConfirming] = useState(false);
  // The question for this call, or null once it is skipped. In setup there is enough to do.
  const [asked, setAsked] = useState<Asked | null>(inSetup ? null : { step: 0, guess: "" });
  const [today] = useState(() => dateIn(ownZone()));
  const practice = usePracticeLanguage(person, () => {
    setRefused(null); // the last one may have been switched off
    reload();
  });
  const roomRef = useRef<Room | null>(null);
  const cameBack = useRef(kept !== null);
  const pressed = useRef(false);
  const name = call?.person ?? person?.name ?? "";
  const [settled, setSettled] = useState(false);
  const ended = status.state === "ended";
  const translating = status.state === "translating";
  const talking = translating || status.state === "connected";
  const elsewhere = talking && !inRoom;
  const done = settled || (talking && inRoom);

  useEffect(() => () => void roomRef.current?.disconnect(), []);

  const mayRing = person !== undefined && ringsPhone(person, me);
  const dials = by !== null && mayRing;
  // Our app rings on their phone, as far as we know. The answer to the press says whether it does.
  const rungInApp = person !== undefined && !by && !byLink && ringsApp(person);
  const ways = useLoad<Ways>(dials && !call ? `/api/people/${person.id}/ways` : null);
  // Someone with an account is rung in the app. Everyone else on their ordinary phone, where this user can
  // do that: that page also says why, if it can't be.
  const direct = !person || byLink || found.looking || foundFor !== null
    ? null
    : person.connection === "on"
      ? `/talk?person=${person.id}`
      : mayRing && !call && !rungInApp && (!by || ways.data?.way === "link")
        ? ordinaryPage(person)
        : null;
  useEffect(() => {
    if (direct) router.replace(direct);
  }, [direct, router]);

  const asks = !inSetup && !direct && person && !person.is_practice;
  const ready = useOwnQuestion(asks ? person.id : null);
  const { question = null, own = null } =
    asked && person ? questionNow(asked, ready, person, today, words) : {};

  const goTo = useCallback((next: Way, why: NoLive | null = null) => {
    setWay(next);
    setFull(why);
    setCall(null);
    keepInAddress(null);
    setError(null);
    setRefused(null);
    window.scrollTo(0, 0);
  }, []);

  // She never picked up: an older worker rings as if a person were to answer, and one without its key
  // gives up at once. The call goes, so that its place is free and nobody plays it later.
  const { state: now, outcome: how, acted } = status;
  const noMammi = Boolean(call?.actor) && !seenMammi && now !== "waiting" && (!acted || how === "failed");
  const waitsForMammi = Boolean(call?.actor) && now === "waiting";
  useEffect(() => {
    if (!call || !(noMammi || waitsForMammi)) return;
    const giveUp = () => {
      const headers = { "X-Host-Key": call.host_key };
      fetch(`/api/calls/${call.id}`, { method: "DELETE", headers }).catch(() => null);
      goTo("recorded", "away");
    };
    const timer = setTimeout(giveUp, noMammi ? 0 : acted ? MAMMI_MS : SOMEONE_THERE_MS);
    return () => clearTimeout(timer);
  }, [call, noMammi, waitsForMammi, acted, goTo]);

  useEffect(() => {
    if (!call || done) return;
    let active = true;
    let pause = askAgainAfter("waiting", dials);
    let timer: ReturnType<typeof setTimeout>;
    // One question at a time: an old answer that arrives late would look like the end of the call.
    const poll = async () => {
      await ask();
      if (active) timer = setTimeout(poll, pause);
    };
    const ask = async () => {
      try {
        const response = await fetch(`/api/calls/${call.id}`, {
          headers: { "X-Host-Key": call.host_key },
          signal: AbortSignal.timeout(5000),
        });
        if (!response.ok || !active) return;
        const next: CallStatus = await response.json();
        if (!active) return;
        pause = askAgainAfter(next.state, dials);
        // The two were together on the page that was here before, and nobody can go back into that room.
        if (cameBack.current && (next.state === "connected" || next.state === "translating")) {
          return setStatus({ state: "ended", outcome: "page_left" });
        }
        if (next.acted && next.state !== "ended" && next.state !== "waiting") setSeenMammi(true);
        setStatus((previous) => {
          // An answer from just before the end, such as the user hanging up. What is over stays over.
          if (previous.state === "ended" && next.state !== "ended") return previous;
          if (next.state !== "waiting" || previous.state === "waiting") return next;
          // The room is gone, but we had seen the call: it's over.
          return previous.state === "ended" ? previous : { state: "ended", outcome: previous.outcome };
        });
      } catch {
        // A missed poll is harmless. The next one catches up.
      }
    };
    timer = setTimeout(poll, pause);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [call, done, dials]);

  useDial({
    id: dials && call && !ended ? call.id : null,
    state: status.state,
    onRing: () => {
      if (call && person) keepDialled({ ...call, person_id: person.id, at: Date.now() });
    },
    onFail: (reason) => {
      if (call) void stopRinging(call.id);
      const why = reason instanceof ApiError ? whyNoPhone(reason.detail, name, words) : null;
      setStatus({ state: "ended", outcome: "not_placed" });
      setSettled(true);
      setError(why);
    },
  });
  useInFront(me?.tells_free && !call?.actor ? call : null, status.state);
  const beforeThem = dials && call !== null && !settled && isBefore(status.state);
  useEffect(() => {
    if (dials && ended) keepDialled(null);
  }, [dials, ended]);
  // Another page: nobody would be there for them. Not when the browser loads this one again.
  const waitsFor = useRef<string | null>(null);
  useEffect(() => {
    waitsFor.current = beforeThem && call ? call.id : null;
  });
  useEffect(
    () => () => {
      if (!waitsFor.current) return;
      void stopRinging(waitsFor.current);
      keepDialled(null);
    },
    [],
  );

  async function giveUp() {
    if (!call) return;
    setBusy(true);
    if (await stopRinging(call.id)) {
      setStatus({ state: "ended", outcome: "gave_up" });
      setSettled(true);
    }
    setBusy(false); // or somebody has picked up, and the page soon says so
  }

  useEffect(() => {
    if (!ended) return;
    const timer = setTimeout(() => setSettled(true), LAST_WORDS_MS);
    return () => clearTimeout(timer);
  }, [ended]);

  useEffect(() => {
    if (!call?.rings) return;
    const timer = setTimeout(() => setRangOut(true), RING_MS);
    return () => clearTimeout(timer);
  }, [call]);

  useRangOut(call?.rings ? call : null, status.state === "waiting", RING_MS);

  // The practice step is done once they have talked, however the user leaves this page. If this
  // doesn't save, setup opens at the practice step again, which is harmless.
  const practised = inSetup && ended && wasACall(status.outcome);
  useEffect(() => {
    if (!practised) return;
    api("/api/me/setup", { method: "PUT", json: { step: "kept" } }).catch(() => null);
  }, [practised]);

  const ringing = Boolean(call?.rings) && !sent && !rangOut;
  const asking = status.state === "checking_me";
  const tab = asking && call ? t.freeTab(call.person) : null;
  useEffect(() => {
    if (!tab) return;
    const title = document.title;
    document.title = tab;
    return () => {
      document.title = title;
    };
  }, [tab]);

  const recorded = me?.styles.filter((one) => one.recorded) ?? [];
  const style =
    recorded.find((one) => one.style === (picked ?? person?.opening_style)) ?? recorded[0];
  const introducing = !me ? t.introducing : style ? t.introducingInYours : t.introducingInAi;


  async function ring(confirmed = false) {
    if (!person) return;
    if (person.suits_now === false && !confirmed) return setConfirming(true);
    if (pressed.current) return; // twice at once is one press, or two calls could ring their phone
    pressed.current = true;
    setBusy(true);
    setError(null);
    setFull(null);
    try {
      // Ask for the microphone now, so the permission prompt doesn't eat the 25 seconds. The AI actor
      // can be listened to without one, so there it is asked for with Join.
      if (way !== "live") await allowMicrophone();
      if (picked && picked !== person.opening_style) {
        await api(`/api/people/${person.id}`, {
          method: "PATCH",
          json: { opening_style: picked },
        });
      }
      const made = dials
        ? {
            ...(await api<Pick<Call, "id" | "host_key" | "person">>(
              `/api/people/${person.id}/phone-call`,
              { method: "POST", json: { confirmed, way: by } },
            )),
            language: person.language,
            rings: false,
          }
        : await api<Call>("/api/calls", {
            method: "POST",
            json: { person_id: person.id, confirmed, ...(way === "live" && { actor: true }) },
          });
      cameBack.current = false;
      setConfirming(false);
      if (status.outcome === "connected") setAsked(null); // it was for the last call
      setStatus(WAITING);
      setSeenMammi(false);
      setSettled(false);
      setCaption(null);
      setStaysOff(false);
      setSent(false);
      setRangOut(false);
      setAsked((now) => now && moved(now, ready)); // it stays for the whole call
      setCall({ ...made, actor: way === "live" });
      // One that rings a phone is kept by its own page, and nobody waits for the made-up Mammi.
      keepInAddress(dials || way === "live" ? null : made.id);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        setCall(null);
        if (reason.detail === OUTSIDE_THEIR_TIMES) {
          reload(); // the page was opened while it still suited them
          return setConfirming(true);
        }
        if (dials) {
          ways.reload(); // if nothing can ring any more, the page that says why comes next
          return setError(whyNoPhone(reason.detail, person.name, words) ?? t.didntStart);
        }
        setRefused(reason.detail as Refusal);
        return;
      }
      const why = whyFull(reason);
      if (why && person.is_practice) return goTo("recorded", why);
      if (way === "live") return goTo("recorded", "away");
      if (why) return setFull(why);
      setError(isMicrophoneDenied(reason) ? t.allowMicrophone : t.didntStart);
    } finally {
      pressed.current = false;
      setBusy(false);
    }
  }

  /** The phone app opens it in a browser that doesn't know the user. No link to copy, on purpose: only
   * the user may answer a practice call. */
  async function openTheirSide() {
    if (!call) return;
    setBusy(true);
    setError((await openFromApp(call, link)) ? null : t.didntGoThrough);
    setBusy(false);
  }

  async function sendAway() {
    if (!call) return;
    setBusy(true);
    setError(null);
    try {
      await talkWithoutAi(call.id);
      // It is on by itself, so their own press ends it for this person. The other one's doesn't.
      const json = { translate_calls: false };
      if (person) {
        await api(`/api/people/${person.id}`, { method: "PATCH", json }).then(
          () => setStaysOff(true),
          () => setError(words.didntSave), // the AI has left all the same
        );
      }
    } catch {
      setError(t.didntGoThrough);
    }
    setBusy(false);
  }

  async function respond(join: boolean) {
    if (!call) return;
    cameBack.current = false;
    setBusy(true);
    setError(null);
    if (join && (call.actor || foundFor !== null)) {
      const allowed = await allowMicrophone().then(
        () => true,
        () => false,
      );
      if (!allowed) {
        setBusy(false);
        return setError(call.actor ? words.practice.liveNoMic : t.allowMicrophone);
      }
    }
    if (join) setInRoom(true);
    try {
      // After the AI has told them to call 112, only while they are still on the line.
      const path =
        status.state === "help"
          ? `/api/help/${call.id}/join`
          : `/api/calls/${call.id}/${join ? "join" : "decline"}`;
      const response = await fetch(path, {
        method: "POST",
        headers: { "X-Host-Key": call.host_key },
      });
      if (!response.ok) throw new Error("the answer was not accepted");
      if (!join) return;
      if (own && person && status.state !== "help") {
        void api(`/api/people/${person.id}/ask/${own.id}/used`, { method: "POST" }).catch(() => null);
      }
      roomRef.current = await joinCall(await response.json(), {
        onAi: setAiHere,
        // The room still says "Join?" for a moment, and later that they stopped or need help.
        onStatus: (next) => {
          if (next.state === "translating" || next.state === "connected") setStatus(next);
        },
        onCaption: setCaption,
        onSpeaking: setTheySpeak,
        onEnd: () => {
          roomRef.current = null;
          setInRoom(false);
          setSettled(true);
          setStatus(({ outcome }) => ({ state: "ended", outcome: outcome ?? "connected" }));
        },
      });
      setStatus((now) =>
        now.state === "translating" ? now : { state: "connected", outcome: now.outcome },
      );
    } catch {
      setInRoom(false);
      setError(join ? t.couldntJoin : t.didntGoThrough);
    } finally {
      setBusy(false);
    }
  }

  const link = call
    ? new URL(`/call?in=${call.language}${person?.is_practice ? "&practice=1" : ""}#${call.id}`, window.location.href).href
    : "";

  if (found.looking || (found.gone && !personId)) {
    return (
      <main className={`${alone} justify-center gap-4 px-6 py-14`}>
        {found.gone ? (
          <>
            <Named />
            <h1 className="text-4xl leading-tight font-semibold text-balance">{t.ended}</h1>
            <Back to="/" center>
              {t.backToToday}
            </Back>
          </>
        ) : found.failed ? (
          <LoadFailed error={found.failed} onRetry={found.again} />
        ) : (
          <Loading />
        )}
      </main>
    );
  }

  if (!people || !person || (by && ((!me && !noMe) || (dials && !call && !ways.data && !ways.failed)))) {
    return (
      <main className={`${alone} justify-center gap-4 px-6 py-14`}>
        {people && !person ? (
          <>
            <Named />
            <p className="text-xl">{words.personGone}</p>
            <Link href="/people" className={secondary}>
              {words.backToPeople}
            </Link>
          </>
        ) : failed ? (
          <LoadFailed error={failed} onRetry={reloadAll} />
        ) : (
          <Loading />
        )}
      </main>
    );
  }

  const limit = full === "away" ? null : full; // only the recorded call speaks of the other
  const cannot = refused ?? person.cannot_ring;
  const wayBack = inSetup ? (
    <Back to="/setup" center>
      {t.backToSetup}
    </Back>
  ) : (
    <Back to="/" center>
      {t.backToToday}
    </Back>
  );
  if (person.is_practice && way === "recorded") {
    return (
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 px-5 py-4 lg:max-w-5xl lg:px-10">
        <Wordmark className="h-9 self-start md:h-12" />
        <PracticeCall
          full={full}
          first={practice.language}
          onLanguage={practice.pick}
          offered={me?.call_languages}
          next={
            <Link href={inSetup ? "/setup" : "/people/new"} className={primary}>
              {inSetup ? words.today.finishSetup : words.today.addReal}
            </Link>
          }
          others={
            cannot ? (
              <p className={hint}>{words.whyNot[cannot]}</p>
            ) : (
              me &&
              !full && (
                <MoreWays
                  me={me}
                  live={(text) => (
                    <button type="button" onClick={() => goTo("live")} className={secondary}>
                      {text}
                    </button>
                  )}
                  both={(text) => (
                    <button type="button" onClick={() => goTo("both")} className={quiet}>
                      {text}
                    </button>
                  )}
                />
              )
            )
          }
        />
        {wayBack}
      </main>
    );
  }
  // Not while the user is needed here. A practice call waits for nobody but them.
  const mayLeave =
    !call ||
    ended ||
    elsewhere ||
    (status.state === "waiting" && !dials) ||
    (person.is_practice && !talking && !asking && status.state !== "help");
  const byPhone = dials && call ? phoneText(status, call.person, words) : null;
  const [title, detail] =
    confirming && !cannot
      ? [t.callAnyway(person.name), notNow(person, words)]
      : !call
        ? [
            cannot ? t.cannotCall(name) : t.call(name),
            cannot ? words.whyNot[cannot] : person.is_practice
                ? way === "live"
                  ? words.practice.liveText(name)
                  : t.practice
                : dials || rungInApp
                  ? words.phones.aboutJoin
                  : me?.can_ring_phones
                  ? t.appOrLink
                  : t.byLink,
          ]
        : byPhone
          ? byPhone
          : asking
            ? [t.free(name)]
            : status.state === "waiting" && !person.is_practice
              ? sent
                ? [t.waitingToOpen(name), t.keepOpen]
                : ringing
                  ? [t.phoneRinging, t.keepOpen]
                  : [t.nowSend(name), t.comeBack]
              : describe(status, name, dials ? t.introducingInAi : introducing, words);
  const opening = me && style && !dials && openingFor(style, me, person);
  const urgent = status.outcome === "emergency";
  const showsAi = call && !confirming && !cannot && !urgent;
  const note = !talking
    ? detail
    : urgent
      ? t.emergencyTogether
      : elsewhere
        ? undefined
      : translating
        ? t.translating
        : aiHere
          ? t.aiLeaving
          : t.aiLeft;

  const ringThem = (
    <button
      type="button"
      onClick={() => ring()}
      disabled={busy || practice.saving}
      className={primary}
    >
      {dials
        ? busy
          ? words.oneMoment
          : call
            ? t.ringAgain
            : t.callNow
        : !person.is_practice
          ? rungInApp
            ? call
              ? t.ringAgain
              : t.callNow
            : call
              ? t.makeNewLink
              : t.makeLink
          : status.outcome === "companion"
            ? t.callNow
            : call
              ? t.ringAgain
              : t.ring}
    </button>
  );

  return (
    <main className={`${alone} justify-between gap-8 px-6 py-8`}>
      {!urgent && <Named mark={Boolean(showsAi)} />}
      {way === "live" && (
        <p className="self-start rounded-2xl bg-[#f2b134] lg:col-span-2 lg:justify-self-start px-4 py-1.5 text-lg leading-snug font-semibold text-[#2b211b]">
          {words.practice.label(name)}
        </p>
      )}
      {/* After a call there is much to read beside it, so it stands at the top. */}
      <div
        className={`flex flex-1 flex-col justify-center gap-4 ${ended ? "lg:self-start" : ""}`}
        aria-live="polite"
      >
        {showsAi && (
          <LogoMark
            state={beforeThem && status.state !== "ringing" ? "calm" : logoFor(status, aiHere)}
            left={asking ? (status.seconds_left ?? JOIN_SECONDS) / JOIN_SECONDS : 1}
            className="mb-2 size-28"
          />
        )}
        <h1
          className={`text-4xl leading-tight font-semibold text-balance ${urgent ? "text-danger" : ""}`}
        >
          {title}
        </h1>
        {asking && (
          <p className="text-6xl font-semibold text-accent tabular-nums" aria-hidden>
            {Math.ceil(status.seconds_left ?? 0).toLocaleString(words.locale)}
          </p>
        )}
        {note && <p className="text-xl text-muted">{note}</p>}
        {!call && dials && typeof ways.data?.minutes_left === "number" && (
          <p className="text-xl font-semibold">
            {words.phones.minutesLeft(ways.data.minutes_left.toLocaleString(words.locale))}
          </p>
        )}
        {staysOff && !translating && talking && (
          <p role="status" className={hint}>
            {t.staysOff}
          </p>
        )}
        {translating && inRoom && <TheirVoice speaks={theySpeak} />}
        {translating && caption && (
          <p lang={langOf(caption)} className="border-l-4 border-accent pl-4 text-2xl">
            {caption}
          </p>
        )}
        {talking && inRoom && !urgent && question && (
          <p className="text-xl">
            <span className="text-muted">{words.question.ask}</span>
            <br />
            <span className="font-semibold">{question}</span>
          </p>
        )}
        {error && <p className="text-xl text-danger">{error}</p>}
        {limit && <p className="text-xl">{words.limits[limit]}</p>}
        {(error || limit) && !call && !person.is_practice && <TryLink full={limit} />}
      </div>
      <Side>
      {call && ended && status.outcome === "companion" && (
        <RecapView key={call.id} callId={call.id} hostKey={call.host_key} person={call.person} />
      )}
      {call && ended && status.outcome === "connected" && asked && question && (
        <TheirAnswer
          key={`answer-${call.id}`}
          person={person}
          question={question}
          guess={asked.guess}
          onSkip={() => setAsked(null)}
        />
      )}
      {call && ended && status.outcome === "connected" && !person.is_practice && (
        <OurTime key={`time-${call.id}`} person={person} />
      )}
      {call &&
        ended &&
        (status.outcome === "companion" || (status.outcome === "connected" && !question)) && (
          <KeepMoment key={`keep-${call.id}`} person={person} />
        )}

      {!call && !cannot && !person.is_practice && person.suits_now === null && (
        <p className="text-xl">{t.timesUnknown}</p>
      )}
      {(!call || ended) && person.is_practice && !person.stopped && me && (
        <PracticeLanguage practice={practice} offered={me.call_languages} disabled={busy} />
      )}

      {/* In sight before every call, because the AI would stay between the two. */}
      {!call && !cannot && !confirming && !dials && me?.can_translate && mayTranslate(person, me) && (
        <TranslateTick key={person.id} person={person} />
      )}
      {/* Who, and one button. How to open and what to ask are a tap away. */}
      {!call && !cannot && !confirming && me && (
        <div>
          {!style && !dials && (
            <Link
              href="/voice"
              className="flex min-h-14 items-center gap-3 border-t border-foreground/10 py-2 focus-visible:outline-4 focus-visible:outline-foreground"
            >
              <span className="min-w-0 flex-1">
                <span className="block font-display text-xl font-semibold">{t.howToOpen}</span>
                <span className={`block ${hint}`}>
                  <Marked text={t.aiVoice}>{(record) => record}</Marked>
                </span>
              </span>
              <span className="text-muted">
                <Chevron />
              </span>
            </Link>
          )}
          {opening && (
            <Fold
              title={
                <>
                  {t.howToOpen}
                  <span className={`${hint} font-normal`}> · {words.styles[style.style]}</span>
                </>
              }
            >
              <fieldset className="flex flex-col gap-3">
                <legend className="sr-only">{t.howToOpen}</legend>
                <div className="flex flex-wrap gap-2">
                  {recorded.map((one) => (
                    <label key={one.style} className={chip}>
                      <input
                        type="radio"
                        name="style"
                        className="sr-only"
                        checked={one === style}
                        onChange={() => setPicked(one.style)}
                      />
                      {words.styles[one.style]}
                    </label>
                  ))}
                </div>
                <p lang={htmlLang(opening.lang)} className="text-xl">
                  “{opening.text}”
                </p>
              </fieldset>
            </Fold>
          )}
          {asked && question && (
            <Fold title={words.question.ask}>
              <AskThem
                question={question}
                byAi={Boolean(own)}
                guess={asked.guess}
                onGuess={(guess) => setAsked(moved(asked, ready, { guess }))}
                onAnother={() => setAsked(moved(asked, ready, { step: asked.step + 1, guess: "" }))}
                onSkip={() => setAsked(null)}
              />
            </Fold>
          )}
        </div>
      )}

      {!call && !cannot && way === "both" && person.is_practice && (
        <Fold title={words.declutter.help}>
          <ol className="flex list-decimal in-[[lang=bn]]:[list-style-type:bengali] flex-col gap-2 pl-6 text-xl">
            <li>{words.setupPractice.ringThem}</li>
            <li>
              <AnswerHint person={person.name} language={practice.language} />
            </li>
            <li>{words.setupPractice.joinOrNot}</li>
          </ol>
          <p className={hint}>{words.setupPractice.headphones}</p>
        </Fold>
      )}
      {!call && !cannot && !confirming && <Foot>{ringThem}</Foot>}
      {!call && !cannot && !confirming && rungInApp && (
        <Fold title={words.phones.others}>
          {mayRing && (
            <Link href={ordinaryPage(person)} className={secondary}>
              {words.phones.onTheirPhone}
            </Link>
          )}
          <Link href={`/ring?person=${person.id}&link=1`} className={secondary}>
            {words.account.linkInstead}
          </Link>
        </Fold>
      )}
      <div className="flex flex-col gap-3">
        {call && ended && !cannot && !confirming && ringThem}
        {confirming && !cannot && (
          <button type="button" onClick={() => ring(true)} disabled={busy} className={secondary}>
            {dials || rungInApp ? t.callNow : t.confirm}
          </button>
        )}
        {ringing && status.state === "waiting" && (
          <p className="text-lg text-muted">{t.ifNoAnswer}</p>
        )}
        {beforeThem && (
          <button type="button" onClick={giveUp} disabled={busy} className={danger}>
            {words.phones.hangUp}
          </button>
        )}
        {dials && ended && byPhone && (
          <Link href={`/ring?person=${person.id}&link=1`} className={secondary}>
            {words.account.linkInstead}
          </Link>
        )}
        {call && !dials && status.state === "waiting" && !person.is_practice && (
          <SendLink
            key={call.id}
            message={messageWithLink(call.language, call.person, Boolean(style))}
            language={call.language}
            link={link}
            note={words.linkMessage.hint}
            onSent={() => setSent(true)}
          />
        )}
        {call && status.state === "waiting" && person.is_practice && !call.actor && (
          <>
            <p className="text-lg text-muted">
              <AnswerHint person={name} language={call.language} /> {t.headphones}
            </p>
            {inApp ? (
              <button type="button" onClick={openTheirSide} disabled={busy} className={secondary}>
                {t.openTheirSide}
              </button>
            ) : (
              <a href={link} target="_blank" rel="noreferrer" className={secondary}>
                {t.openTheirSide}
              </a>
            )}
          </>
        )}
        {(asking || status.state === "companion") && (
          <button
            type="button"
            onClick={() => respond(true)}
            disabled={busy}
            className={primary}
          >
            {t.join}
          </button>
        )}
        {status.state === "help" && (
          <button type="button" onClick={() => respond(true)} disabled={busy} className={danger}>
            {words.help.join}
          </button>
        )}
        {asking && (
          <button
            type="button"
            onClick={() => respond(false)}
            disabled={busy}
            className={secondary}
          >
            {t.notNowButton}
          </button>
        )}
        {translating && inRoom && (
          <button type="button" onClick={sendAway} disabled={busy} className={secondary}>
            {t.withoutAi}
          </button>
        )}
        {talking && inRoom && <SpeakerButton />}
        {talking && inRoom && (
          <button
            type="button"
            onClick={() => void roomRef.current?.disconnect()}
            className={danger}
          >
            {t.leave}
          </button>
        )}
        {/* It needs no microphone and no free line, so there is always this one. */}
        {(!call || ended) && person.is_practice && (
          <button type="button" onClick={() => goTo("recorded")} className={cannot ? primary : error ? secondary : quiet}>
            {words.practice.tryIt}
          </button>
        )}
        {mayLeave &&
          (practised ? (
            <Link href="/setup" className={secondary}>
              {words.today.finishSetup}
            </Link>
          ) : (
            wayBack
          ))}
      </div>
      </Side>
    </main>
  );
}
