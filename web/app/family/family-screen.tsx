"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fromBrowser } from "@/lib/offer";
import { remembered } from "@/components/screens";
import { ApiError, api } from "@/lib/api";
import { canCall, type End, type FamilyRoom, prepare, type Snapshot } from "@/lib/family/call";
import { type Hosting, hosting, keepHosting, keepSeat, keptSeat } from "@/lib/family/kept";
import {
  addLine,
  ASK_MS,
  type Closed,
  type Line,
  needsAi,
  type News,
  type Place,
  places,
  tidied,
  whyClosed,
} from "@/lib/family/room";
import { htmlLang, isLanguage, type Language } from "@/lib/languages";
import { AtTheDoor, type Look } from "./at-the-door";
import { NoWayIn } from "./no-way-in";
import { Help } from "./help";
import { InCall } from "./in-call";
import { useFamilyWords } from "./use-family-words";

type Joined = { id: string; url: string; token: string; identity: string; seat: string };
type Stage =
  | { at: "opening" }
  | { at: "door"; look: Look; busy: boolean }
  | { at: "closed"; why: Closed | "oldBrowser" }
  | { at: "in" }
  | { at: "over"; why: End };

/** Waits between tries to come back by itself, in seconds. Then they press for it. */
const TRIES = [0, 1, 2, 4, 8, 15, 30];
/** How long "please say that again" stands there. */
const ASKED_MS = 12_000;
/** No sentence takes longer to say. */
const LONGEST_MS = 40_000;

const code = () => window.location.hash.slice(1);

class NotIn extends Error {
  readonly why: Closed;
  constructor(why: Closed) {
    super(why);
    this.why = why;
  }
}

const whyNot = (error: unknown) =>
  error instanceof NotIn
    ? error.why
    : error instanceof ApiError
      ? whyClosed(error.status, error.detail)
      : "failed";

const lookAt = (seat?: string) =>
  api<Look>("/api/family/look", { method: "POST", json: { code: code() || undefined, seat } });

/** `again`: after somebody has sent it away, which only whoever made the link may undo. */
async function askForAi(again?: true) {
  const seat = keptSeat(code())?.seat;
  const { ai } = await api<{ ai: boolean }>("/api/family/ai", { method: "POST", json: { seat, again } });
  if (again && !ai) throw new Error("it can't come");
}

/** Taken out by the host, or gone again because many came at once and the host's place is kept. */
async function whyTakenOut(seat: string): Promise<Closed> {
  try {
    const look = await lookAt(seat);
    return look.state === "open" ? "failed" : look.state;
  } catch (error) {
    return whyNot(error);
  }
}

/** Until the page is in front of them and there is a network again. */
async function whenAwake() {
  while (document.visibilityState !== "visible" || !navigator.onLine) {
    await new Promise((go) => setTimeout(go, 500));
  }
}

export function FamilyScreen() {
  const [stage, setStage] = useState<Stage>({ at: "opening" });
  const [language, setLanguage] = useState<Language | null>(null);
  /** The page starts in some language, but which one they speak is for them to say. */
  const [chosen, setChosen] = useState(false);
  const [name, setName] = useState("");
  const [host, setHost] = useState<Hosting | null>(null);
  const [now, setNow] = useState<Snapshot | null>(null);
  const [everyone, setEveryone] = useState<Place[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  /** What the AI says aloud right now, and whose words they are. */
  const [spokenNow, setSpokenNow] = useState<{ from: string; id: string } | null>(null);
  const [asked, setAsked] = useState<{ name: string | null } | null>(null);
  const [help, setHelp] = useState<{ who: string; name: string; open: boolean } | null>(null);
  const [again, setAgain] = useState(false);
  const room = useRef<FamilyRoom | null>(null);
  const mySeat = useRef(""); // also in a browser that keeps nothing
  const names = useRef(new Map<string, string>());
  const here = useRef(true);
  const spoken = useFamilyWords(language);

  const open = useCallback(async () => {
    const own = hosting();
    // An alert opens this page without the code, because we don't have it: only their browser does.
    if (!code() && own) window.history.replaceState(null, "", `#${own.code}`);
    const mine = own?.code === code() ? own : null;
    const seat = keptSeat(code());
    setHost(mine);
    const reads = remembered();
    const known = seat?.language ?? mine?.language;
    const guess = known ?? (reads !== "en" ? reads : fromBrowser(navigator.languages));
    setLanguage((before) => before ?? guess ?? "en");
    // An English phone says nothing about what someone speaks.
    setChosen((before) => before || guess !== undefined);
    if (!canCall()) return setStage({ at: "closed", why: "oldBrowser" });
    try {
      const look = await lookAt(seat?.seat);
      if (!here.current) return;
      setName((before) => before || seat?.name || (mine && look.host) || "");
      // Someone who was in the call has a place, and so has the host.
      if (look.state === "open" || (look.state === "full" && (seat || mine))) {
        setStage({ at: "door", look, busy: false });
      } else {
        if (look.state === "over" && mine) keepHosting(null);
        setStage({ at: "closed", why: look.state });
      }
    } catch (error) {
      if (here.current) setStage({ at: "closed", why: whyNot(error) });
    }
  }, []);

  useEffect(() => {
    here.current = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the link is known only in the browser
    void open();
    const another = () => window.location.reload(); // another link in the same tab
    window.addEventListener("hashchange", another);
    return () => {
      here.current = false;
      window.removeEventListener("hashchange", another);
      void room.current?.leave();
    };
  }, [open]);

  const nameOf = (who: string) => names.current.get(who) ?? "?";

  function heard(news: News) {
    if (news.kind === "line") {
      const name = nameOf(news.from);
      setLines((before) => addLine(before, { ...news, name }));
    } else if (news.kind === "speaking") {
      const { from, id } = news;
      setSpokenNow((before) => (news.on ? { from, id } : before?.id === id ? null : before));
    } else if (news.kind === "help") {
      setHelp({ who: news.from, name: nameOf(news.from), open: true });
    } else {
      setAsked({ name: news.from && nameOf(news.from) });
    }
  }

  /** Comes in. Throws with the reason if that isn't possible. */
  async function comeIn(speaks: Language, called: string) {
    const door = prepare(); // in the press itself
    await door.asked;
    const current = hosting();
    const own = current?.code === code() ? current : null;
    let joined: Joined;
    try {
      joined = await api<Joined>("/api/family/join", {
        method: "POST",
        json: {
          name: called,
          language: speaks,
          agreed: true,
          adult: true,
          ...(own ? { host_key: own.host_key, id: own.id } : {}),
          ...(own ? {} : { code: code(), seat: keptSeat(code())?.seat }),
        },
      });
    } catch (error) {
      void door.giveUp();
      throw error;
    }
    keepSeat({ code: code(), seat: joined.seat, name: called, language: speaks });
    names.current.set(joined.identity, called);
    mySeat.current = joined.seat;
    let ended = false;
    try {
      const entered = await door.enter(joined, speaks, {
        onChange(next) {
          for (const one of next.others) names.current.set(one.identity, one.name);
          setNow(next);
          setEveryone((before) => tidied(places(before, next.others)));
          const who = next.status?.help;
          if (!who) return;
          const name = nameOf(who);
          setHelp((before) => (before?.who === who ? before : { who, name, open: true }));
        },
        onNews: heard,
        onEnd: (why) => {
          ended = true;
          room.current = null;
          if (why === "lost" && here.current) void comeBack(speaks, called);
          else if (why === "out") void wentOut(joined.seat);
          else setStage({ at: "over", why });
        },
      });
      if (!here.current) return void entered.leave();
      if (ended) return;
      room.current = entered;
      // Whoever came in last goes out again if there are too many. The server decides it when it looks.
      if (!own) await lookAt(joined.seat).catch(() => null);
      if (room.current === entered) setStage({ at: "in" });
    } catch {
      // LiveKit counts too: when several come at once, the thirteenth learns it only here.
      const look = await lookAt().catch(() => null);
      throw new NotIn(look?.state === "full" ? "full" : "failed");
    }
  }

  async function wentOut(seat: string) {
    const why = await whyTakenOut(seat);
    if (why === "full" || why === "failed") keepSeat(null); // they come in anew, once there is a place
    if (here.current) setStage({ at: "closed", why });
  }

  /** The connection broke off. The screen stays, and says so, while this tries. */
  async function comeBack(speaks: Language, called: string) {
    setAgain(true);
    try {
      for (const seconds of TRIES) {
        await new Promise((go) => setTimeout(go, seconds * 1000));
        await whenAwake();
        if (!here.current) return;
        try {
          return await comeIn(speaks, called);
        } catch (error) {
          const why = whyNot(error);
          if (why !== "failed" && why !== "busy") return setStage({ at: "closed", why });
        }
      }
      setStage({ at: "over", why: "lost" });
    } finally {
      setAgain(false);
    }
  }

  async function press() {
    if (stage.at !== "door" || !language) return;
    setStage({ ...stage, busy: true });
    try {
      await comeIn(language, name.trim());
    } catch (error) {
      setStage({ at: "closed", why: whyNot(error) });
    }
  }

  const inside = stage.at === "in";

  // People of two languages are here and the AI isn't. Every page may ask: only one AI comes.
  const wants =
    inside && now !== null && needsAi(now.status, now.ai, [now.me, ...now.others].map((one) => one.language));
  useEffect(() => {
    if (!wants) return;
    const ask = () => void askForAi().catch(() => null);
    // Not at once: whoever came in last has just sent for it.
    const first = setTimeout(ask, 1500);
    const timer = setInterval(ask, ASK_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [wants]);

  // A phone that lies on the table would go dark, and the microphone with it.
  useEffect(() => {
    if (!inside) return;
    let lock: WakeLockSentinel | null = null;
    let active = true;
    const stay = () => {
      if (document.visibilityState !== "visible") return;
      navigator.wakeLock?.request("screen").then(
        (got) => {
          if (active) lock = got;
          else void got.release();
        },
        () => null, // the battery is low, or this browser can't
      );
    };
    stay();
    document.addEventListener("visibilitychange", stay);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", stay);
      void lock?.release().catch(() => null);
    };
  }, [inside]);

  // If the word that it has ended gets lost.
  useEffect(() => {
    if (!spokenNow) return;
    const timer = setTimeout(() => setSpokenNow(null), LONGEST_MS);
    return () => clearTimeout(timer);
  }, [spokenNow]);

  useEffect(() => {
    if (!asked) return;
    const timer = setTimeout(() => setAsked(null), ASKED_MS);
    return () => clearTimeout(timer);
  }, [asked]);

  async function speak(wanted: Language) {
    await api("/api/family/language", { method: "POST", json: { seat: mySeat.current, language: wanted } });
    room.current?.speaks(wanted);
    setLanguage(wanted);
    setLines([]); // they were in the other language
    const seat = keptSeat(code());
    if (seat) keepSeat({ ...seat, language: wanted });
  }

  /** Whoever was taken out knew the old link, so there is a new one, also at the top of this page. */
  function newLink(next: string) {
    const seat = keptSeat(code());
    const own = hosting();
    if (own) {
      keepHosting({ ...own, code: next });
      setHost({ ...own, code: next });
    }
    if (seat) keepSeat({ ...seat, code: next });
    window.history.replaceState(null, "", `#${next}`);
  }

  if (!spoken) return <main aria-busy className="min-h-dvh" />;
  const { words, shown } = spoken;

  const page =
    stage.at === "in" && now ? (
      <InCall
        words={words}
        language={isLanguage(now.me.language) ? now.me.language : shown}
        now={again ? { ...now, comingBack: true } : now}
        places={everyone}
        lines={lines}
        aloud={spokenNow}
        askedBy={asked}
        host={host}
        room={room}
        onSpeak={speak}
        onBringBack={() => askForAi(true)}
        onNewLink={newLink}
        onEnded={() => keepHosting(null)}
      />
    ) : stage.at === "opening" ? (
      <p className="m-auto text-2xl text-muted">{words.opening}</p>
    ) : stage.at === "door" ? (
      <AtTheDoor
        words={words}
        look={stage.look}
        busy={stage.busy}
        host={host !== null}
        language={chosen ? language : null}
        onLanguage={(wanted) => {
          setLanguage(wanted);
          setChosen(true);
        }}
        name={name}
        onName={setName}
        onCome={press}
      />
    ) : (
      <NoWayIn
        words={words}
        why={stage.at === "in" ? "failed" : stage.why}
        host={host !== null}
        onAgain={() => {
          setStage({ at: "opening" });
          void open();
        }}
      />
    );

  return (
    <div lang={htmlLang(shown)} className="flex min-h-dvh flex-col wrap-anywhere">
      {help && (
        <Help
          words={words}
          me={help.who === now?.me.identity}
          name={help.name}
          open={help.open}
          inCall={inside}
          onOpen={(open) => setHelp({ ...help, open })}
          onCall={() => void room.current?.leave()}
        />
      )}
      {page}
    </div>
  );
}
