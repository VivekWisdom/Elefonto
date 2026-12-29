"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { tellThePage } from "@/lib/at-once";
import { dayHeading } from "@/lib/calendar";
import { useRinging } from "@/lib/elephant-voice";
import { keepHelp } from "@/lib/late";
import type { Live } from "@/lib/live-elephant";
import { after, type Did, type Happened, NOTHING } from "@/lib/live-talk";
import { callPath, pathOf } from "@/lib/tell";
import { clockText } from "@/lib/times";
import { primary, quiet } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { useWords } from "./screens";

type Props = {
  onClose: () => void;
  /** It couldn't begin or broke off. With the error, if the server refused it. */
  onFailed: (error?: unknown) => void;
};

/**
 * The live talk, over the page. The microphone is on from "I'm listening" until he is closed, and the
 * screen says so all that time. He says what he does, and each thing stands here with Undo. A press on
 * a button counts like the word. He is gone at once when a call rings, the page is hidden or another
 * page needs the microphone.
 */
export function LiveElephant({ onClose, onFailed }: Props) {
  const words = useWords();
  const t = words.tell;
  const router = useRouter();
  const rings = useRinging();
  const live = useRef<Live | null>(null);
  const [shown, setShown] = useState(NOTHING);
  const [me, setMe] = useState("");
  const [him, setHim] = useState("");
  const [denied, setDenied] = useState(false);
  const [busy, setBusy] = useState(false);

  function happened(what: Happened) {
    setShown((now) => after(now, what));
    if (what.type === "danger") keepHelp("danger"); // above every page, also once he has gone
    if (what.type === "unchecked") keepHelp((now) => now ?? "unsure");
    if (what.type === "did" || what.type === "undone") tellThePage();
    if (what.type === "bye") onClose();
    if (what.type === "broken") onFailed();
    if (what.type === "go" && what.to !== "call") router.push(pathOf(what.to, what.person ?? undefined));
    if (what.type === "go" && what.to === "call" && what.person) {
      onClose(); // that page needs the microphone, and decides whether it may ring
      router.push(callPath(what.person));
    }
  }
  const hears = useRef(happened);
  useEffect(() => {
    hears.current = happened;
  });

  useEffect(() => {
    let gone = false;
    async function begin() {
      try {
        const { talkToHim } = await import("@/lib/live-elephant");
        live.current = await talkToHim(
          {
            onHappened: (what) => {
              // 112 shows also after he was closed.
              if (!gone || what.type === "danger" || what.type === "unchecked") hears.current(what);
            },
            onWords: (who, text) => {
              if (!gone) (who === "me" ? setMe : setHim)(text);
            },
            onEnd: () => !gone && onClose(),
          },
          () => gone,
        );
      } catch (error) {
        if (gone) return;
        if (error instanceof DOMException && error.name === "NotAllowedError") setDenied(true);
        else onFailed(error);
      }
    }
    const hidden = () => document.visibilityState === "hidden" && onClose();
    const soon = setTimeout(begin); // not twice where React runs this twice
    document.addEventListener("visibilitychange", hidden);
    return () => {
      gone = true;
      clearTimeout(soon);
      document.removeEventListener("visibilitychange", hidden);
      live.current?.leave();
      live.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one talk for each time he is opened
  }, []);

  useEffect(() => {
    if (rings) onClose();
  }, [rings, onClose]);

  async function press(what: string) {
    setBusy(true);
    const done = await live.current?.press(what);
    setBusy(false);
    if (!done) setShown((now) => ({ ...now, failed: true }));
  }

  if (denied) {
    return (
      <p role="alert" className="py-2 text-lg text-danger">
        {words.record.allowMicrophone}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2 pb-1 text-lg">
      <p role="status" className={shown.listens ? "listens live font-semibold" : "text-muted"}>
        {shown.listens ? t.hears : words.oneMoment}
      </p>
      {me && <p className="text-muted wrap-anywhere">{me}</p>}
      {him && <p className="text-xl font-semibold wrap-anywhere">{him}</p>}
      {shown.failed && (
        <p role="alert" className="text-danger">
          {words.didntSave}
        </p>
      )}
      {shown.asks && (
        <button type="button" disabled={busy} onClick={() => press("yes")} className={primary}>
          {shown.asks.what === "call" ? t.yesCall : words.tour.yes}
        </button>
      )}
      <ul className="flex flex-col gap-1 empty:hidden">
        {shown.done.map((one) => (
          <li key={one.n} className="flex items-center justify-between gap-3">
            <span className={`wrap-anywhere ${one.undone ? "text-muted" : ""}`}>
              {one.undone ? t.undone : lineOf(one, words)}
            </span>
            {one.undo && !one.undone && (
              <button
                type="button"
                disabled={busy}
                onClick={() => press(`undo:${one.n}`)}
                className={`${quiet} shrink-0`}
              >
                {t.undo}
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** "Done · Sunday · 6 PM · Nani". One that was deleted is crossed out. */
function lineOf({ what, person, reminder }: Did, words: Words) {
  if (what === "put_aside") return words.tell.notedNotToday(person.name);
  if (what === "talked") return words.tell.notedTalked(person.name);
  const when = reminder ? whenOf(reminder, words) : [];
  if (what === "deleted") return <s>{[...when, person.name].join(" · ")}</s>;
  return [words.tell.done, ...when, person.name].join(" · ");
}

function whenOf({ date, time }: { date: string; time: string | null }, words: Words) {
  return [dayHeading(date, words), ...(time ? [clockText(time, words)] : [])];
}

