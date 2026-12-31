"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang, langOf } from "@/lib/languages";
import { watchScreen } from "@/lib/on-screen";
import type { Person } from "@/lib/people";
import { clockIn, dateIn, dayAndMonth, ownZone } from "@/lib/times";
import { heading, hint, secondary } from "@/lib/ui";
import { AgreeToWrite, type Writing } from "./agree-to-write";
import { Chevron } from "./chevron";
import { sheet } from "./columns";
import { LoadFailed } from "./load-failed";
import { Marked } from "./marked";
import { type Recap, RecapBody } from "./recap-body";
import { RemoveMessage } from "./remove-message";
import { ReportText } from "./report-text";
import { useMe, useWords } from "./screens";
import { maySend } from "./voice-message";
import { WriteDirectly } from "./write-directly";
import { WriteText } from "./write-text";

const LOOK_MS = 5_000;
/** A text can turn up a little late, so the server looks back this far (`LATE` there), and a bit. */
const LATE_MS = 11_000;

type Sent = {
  kind: "message";
  at: string;
  id: string;
  text: string;
  /** What the voice said, if that was a translation. */
  says: string | null;
  language: CallLanguage;
  /** Or else as text. */
  in_voice: boolean;
  opened: boolean;
  /** An answer to it was a call for help, even if the two have talked since. */
  urgent: boolean;
  /** It can't be opened, and `text` is empty. */
  broken?: boolean;
};
export type Answer = {
  kind: "answer";
  at: string;
  /** Of the message it belongs to. */
  id: string;
  text: string;
  shown: string | null;
  /** They may need help, and the two haven't talked since. */
  urgent: boolean;
  broken?: boolean;
};
/** Between two accounts. Each has their own copy, and neither learns whether it was read. */
export type Text = {
  kind: "text";
  at: string;
  id: string;
  text: string;
  mine: boolean;
  broken?: boolean;
};
type Card = {
  kind: "recap";
  at: string;
  recap: Recap & { id: string; is_sample: boolean; incoming: boolean };
};
type Entry = Sent | Answer | Text | Card | { kind: "talked"; at: string };
export type ChatPart = {
  /** Oldest first. */
  entries: Entry[];
  more: boolean;
  /** Of the whole chat, also what isn't in `entries`: something to delete, and a call for help. */
  has_texts?: boolean;
  had_help?: boolean;
  /** Null: the two aren't connected. */
  writing?: Writing | null;
};

/** The same one always has the same key, wherever it was read. */
function keyOf(one: Entry) {
  return `${one.kind} ${"id" in one ? one.id : one.kind === "recap" ? one.recap.id : one.at}`;
}

const isText = (one: Entry) => ["message", "answer", "text"].includes(one.kind);
/** Of the message, also for its answer. */
const messageOf = (one: Entry) => (one.kind === "message" || one.kind === "answer" ? one.id : null);
const dayOf = (one: Entry) => dateIn(ownZone(), new Date(one.at));

type Props = {
  person: Person;
  /** Changes when the two have talked, so that the chat is read again. */
  version: string;
  /** After something was deleted: their call for help may have gone with it. */
  onRemoved: () => void;
  /** What stands above the chat: their yes, a stop, and the call button. */
  children: React.ReactNode;
};

/** The chat under what matters more than it. Where it is switched off, only that. */
export function ChatBelow({ on, ...props }: Props & { on?: boolean }) {
  return on ? <Chat {...props} /> : props.children;
}

/** Everything between the user and one person in one place, on that person's page. */
function Chat({ person, version, onRemoved, children }: Props) {
  const words = useWords();
  const t = words.chat;
  const me = useMe();
  const paused = me?.paused?.includes("chat");
  const path = `/api/people/${person.id}/chat?timezone=${encodeURIComponent(ownZone())}`;
  const texts = `/api/people/${person.id}/chat/texts`;
  const { data, failed, reload } = useLoad<ChatPart>(path);
  /** What was asked for before the newest part. Once that is read again, it no longer fits. */
  const [before, setBefore] = useState<{ part: ChatPart; of: ChatPart | null } | null>(null);
  const older = before?.of === data ? before.part : null;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const read = useRef(version);
  /** Texts that came or were sent since the chat was read, and after how many readings. */
  const [news, setNews] = useState<{ text: Text; turn: number }[]>([]);
  const turn = useRef(0);
  /** What was deleted. It is gone at once, also when the chat can't be read again just then. */
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [cleared, setCleared] = useState<ChatPart | null>(null);
  /** Goes up when something is deleted: what was asked for before that may still have it. */
  const deleted = useRef(0);
  /** The newest of what a look has brought. Never one that the user sent: something from the other
   * one may have come before it that this page doesn't know yet. */
  const looked = useRef<string | null>(null);
  /** Said here since the chat was read. */
  const [said, setSaid] = useState<{ writing: Writing; of: ChatPart | null } | null>(null);
  const direct = person.connection === "on";
  const [draft, setDraft] = useState("");
  const writing = said?.of === data ? said.writing : (data?.writing ?? null);

  const readAgain = useCallback(() => {
    turn.current += 1;
    reload();
  }, [reload]);

  useEffect(() => {
    if (read.current === version) return;
    read.current = version;
    readAgain();
  }, [version, readAgain]);

  // Only now, or they would be away until it is read.
  useEffect(() => setNews((now) => now.filter((one) => one.turn === turn.current)), [data]);

  async function run(change: () => Promise<void>, otherwise: string) {
    setBusy(true);
    setError(null);
    try {
      await change();
    } catch {
      setError(otherwise);
    } finally {
      setBusy(false);
    }
  }

  const all = [
    ...(older?.entries ?? []),
    ...(data?.entries ?? []),
    ...news.map((one) => one.text),
  ].filter((one) => !gone.has(keyOf(one)));
  const entries = [...new Map(all.map((one) => [keyOf(one), one])).values()].sort(
    (one, other) => Date.parse(one.at) - Date.parse(other.at),
  );
  const more = (older ?? data)?.more;
  const newestCard = entries.findLast((one) => one.kind === "recap");
  const whole = data === cleared ? null : data;

  const showOlder = () =>
    run(async () => {
      const first = encodeURIComponent(entries[0].at);
      const found = await api<ChatPart>(`${path}&before=${first}`);
      const part = { ...found, entries: [...found.entries, ...(older?.entries ?? [])] };
      setBefore({ part, of: data });
    }, t.olderFailed);

  const add = (found: Text[]) =>
    setNews((now) => {
      const had = new Set(now.map((one) => one.text.id));
      const fresh = found.filter((one) => !had.has(one.id));
      return fresh.length ? [...now, ...fresh.map((text) => ({ text, turn: turn.current }))] : now;
    });

  async function look() {
    if (writing === "wait") {
      const now = await api<{ writing: Writing | null }>(`${texts}/agreed`);
      if (now.writing) setSaid({ writing: now.writing, of: data });
      return;
    }
    const times = [data?.entries.at(-1)?.at, looked.current].filter((one) => one != null);
    const after = times.sort((one, other) => Date.parse(one) - Date.parse(other)).at(-1);
    const asks = new URLSearchParams(after ? { after } : {});
    // What this page has already, or the server would open the same ones every time.
    const from = after ? Date.parse(after) - LATE_MS : 0;
    const have = entries.filter((one) => one.kind === "text" && Date.parse(one.at) > from);
    for (const one of have.slice(-50)) if (one.kind === "text") asks.append("have", one.id);
    const before = deleted.current;
    const found = await api<Text[]>(`${texts}?${asks}`);
    if (before !== deleted.current || !found.length) return;
    looked.current = found[found.length - 1].at;
    add(found);
  }
  const place = useWhileSeen(direct && (writing === "on" || writing === "wait"), look);

  /** Those of the other one that Today can leave out now. */
  const shown = useRef(new Set<string>());
  const theirs = entries.filter((one) => one.kind === "text" && !one.mine);
  const end = useWhileSeen<HTMLDivElement>(theirs.length > 0, async () => {
    const ids = theirs.flatMap((one) => ("id" in one && !shown.current.has(one.id) ? one.id : []));
    if (!ids.length) return;
    await api(`${texts}/seen`, { method: "POST", json: { ids: ids.slice(-100) } });
    for (const id of ids.slice(-100)) shown.current.add(id);
  });

  /** One of them, or everything if there is no `which`. */
  const remove = (which: string, goes: (one: Entry) => boolean) =>
    run(async () => {
      await api(`/api/people/${person.id}${which || "/chat"}`, { method: "DELETE" });
      deleted.current += 1;
      setGone((now) => new Set([...now, ...entries.filter(goes).map(keyOf)]));
      if (!which) setCleared(data);
      readAgain();
      onRemoved();
    }, words.didntSave);

  return (
    <>
      {children}
      {/* As high as the window, so that all of it is in sight: what was said, and the box to write in. */}
      <section
        ref={place}
        className={`flex min-h-[calc(100dvh-5.5rem)] flex-col gap-3 wide:col-start-1 wide:min-h-[calc(100dvh-16rem)] ${sheet}`}
      >
        <h2 className={heading}>{t.title}</h2>
        {!data && failed && <LoadFailed error={failed} onRetry={reload} />}
        {!entries.length && <p className={`${hint} flex-1`}>{data && t.empty}</p>}
        {entries.some((one) => one.kind === "recap" && one.recap.is_sample) && (
          <p className={hint}>{words.person.samples}</p>
        )}
        {error && (
          <p role="alert" className="text-xl text-danger">
            {error}
          </p>
        )}
        {entries.length > 0 && (
          // Turned round, so that the browser itself begins at the end, and stays where it is when
          // something is put in at the top.
          <div
            role="log"
            aria-label={t.title}
            tabIndex={0}
            className="flex min-h-48 flex-1 basis-[0px] flex-col-reverse overflow-y-auto rounded-3xl border-2 border-foreground/10 bg-foreground/5 p-3 focus-visible:outline-4 focus-visible:outline-foreground"
          >
            {/* So this is at the end. */}
            <div ref={end} aria-hidden className="h-2 shrink-0" />
            <ol className="flex flex-col gap-4">
              {more && (
                <li>
                  <button type="button" disabled={busy} className={secondary} onClick={showOlder}>
                    {t.older}
                  </button>
                </li>
              )}
              {entries.map((one, i) => (
                <li key={keyOf(one)} className="flex flex-col">
                  {(i === 0 || dayOf(one) !== dayOf(entries[i - 1])) && (
                    <p className="self-center pb-3 text-lg font-semibold text-muted">
                      {dayAndMonth(new Date(one.at), words)}
                    </p>
                  )}
                  {one.kind === "message" && (
                    <Mine
                      sent={one}
                      busy={busy}
                      onRemove={() =>
                        remove(`/messages/${one.id}`, (other) => messageOf(other) === one.id)
                      }
                    />
                  )}
                  {one.kind === "answer" && (
                    <Theirs
                      answer={one}
                      name={person.name}
                      busy={busy}
                      onRemove={() => remove(`/messages/${one.id}/answer`, (other) => other === one)}
                    />
                  )}
                  {one.kind === "text" && (
                    <Direct
                      text={one}
                      name={person.name}
                      busy={busy}
                      onRemove={() => remove(`/chat/texts/${one.id}`, (other) => other === one)}
                    >
                      {me?.can_report && !one.mine && (
                        <ReportText
                          path={`${texts}/${one.id}`}
                          name={person.name}
                          readable={!one.broken}
                          connected={direct}
                          onEnded={onRemoved}
                        />
                      )}
                    </Direct>
                  )}
                  {one.kind === "recap" && (
                    <OnlyYou
                      card={one}
                      person={person}
                      open={one === newestCard}
                      onForgotten={() => {
                        deleted.current += 1;
                        readAgain();
                        onRemoved();
                      }}
                    />
                  )}
                  {one.kind === "talked" && <Talked />}
                </li>
              ))}
            </ol>
          </div>
        )}
        {maySend(person) &&
          !paused &&
          (direct ? (
            <>
              {writing === "on" && (
                <>
                  <p className={hint}>
                    <Marked text={t.noAi}>
                      {(number) => (
                        <a
                          href={`tel:${number}`}
                          className="-m-2 inline-block p-2 font-semibold text-danger underline focus-visible:outline-4 focus-visible:outline-foreground"
                        >
                          {number}
                        </a>
                      )}
                    </Marked>
                  </p>
                  <WriteDirectly
                    person={person}
                    text={draft}
                    onText={setDraft}
                    onSent={(sent) => add([sent])}
                    onNotAgreed={(now) => setSaid({ writing: now, of: data })}
                  />
                </>
              )}
              {(writing === "ask" || writing === "wait") && (
                <AgreeToWrite
                  person={person}
                  writing={writing}
                  onAgreed={(now) => setSaid({ writing: now, of: data })}
                />
              )}
            </>
          ) : (
            <div data-tour="write">
              <WriteText person={person} onSent={readAgain} />
            </div>
          ))}
        {(whole?.has_texts || entries.some(isText)) && (
          <RemoveMessage
            small
            ask={t.removeAll}
            warning={[
              t.removeAllWarning,
              entries.some((one) => one.kind === "text") && t.ownCopy,
              (whole?.had_help || entries.some((one) => "urgent" in one && one.urgent)) &&
                t.removeHelp,
            ]
              .filter(Boolean)
              .join(" ")}
            busy={busy}
            onRemove={() => remove("", isText)}
          />
        )}
      </section>
    </>
  );
}

/** Calls `look` now and every few seconds, only while the element is on the screen and in sight. */
function useWhileSeen<Place extends HTMLElement>(on: boolean, look: () => Promise<void>) {
  const place = useRef<Place>(null);
  const latest = useRef(look);
  useEffect(() => {
    latest.current = look;
  }, [look]);
  useEffect(() => {
    if (!on || !place.current) return;
    let [seen, asking] = [false, false];
    async function ask() {
      if (!seen || asking || document.visibilityState !== "visible") return;
      asking = true;
      // A failure needs no words: it asks again in a moment.
      await latest.current().catch(() => null);
      asking = false;
    }
    const unwatch = watchScreen(place.current, (now) => {
      seen = now;
      void ask();
    });
    const timer = setInterval(ask, LOOK_MS);
    document.addEventListener("visibilitychange", ask);
    return () => {
      unwatch();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", ask);
    };
  }, [on]);
  return place;
}

const bubble = "max-w-[88%] rounded-3xl px-4 py-3 text-xl whitespace-pre-wrap wrap-anywhere";

type Removing = { busy: boolean; onRemove: () => void };

/** Only ever shown as text: nothing in it becomes a link or a part of the page. */
function Mine({ sent, busy, onRemove }: { sent: Sent } & Removing) {
  const words = useWords();
  const t = words.family;
  const [read, unread] = sent.in_voice
    ? [t.sayHeard, t.sayUnheard]
    : [words.chat.opened, words.chat.unopened];
  return (
    <div className="flex flex-col items-end gap-1">
      <p lang={langOf(sent.text)} className={`${bubble} rounded-br-md bg-accent text-white`}>
        <span className="sr-only">{words.thread.you}: </span>
        {sent.broken ? <Broken /> : sent.text}
      </p>
      {sent.says && (
        <p lang={htmlLang(sent.language)} className="max-w-[88%] text-lg text-muted wrap-anywhere">
          {sent.says}
        </p>
      )}
      <More at={sent.at} state={sent.opened ? read : unread}>
        <RemoveMessage
          ask={t.sayRemove}
          warning={sent.urgent && words.chat.removeHelp}
          busy={busy}
          onRemove={onRemove}
        />
      </More>
    </div>
  );
}

/** To or from someone with an account of their own. */
function Direct({
  text,
  name,
  busy,
  onRemove,
  children,
}: { text: Text; name: string; children?: React.ReactNode } & Removing) {
  const words = useWords();
  const [side, looks] = text.mine
    ? ["items-end", "rounded-br-md bg-accent text-white"]
    : ["items-start", "rounded-bl-md bg-white shadow-sm"];
  return (
    <div className={`flex flex-col gap-1 ${side}`}>
      <p lang={langOf(text.text)} className={`${bubble} ${looks}`}>
        <span className="sr-only">{text.mine ? words.thread.you : name}: </span>
        {text.broken ? <Broken /> : text.text}
      </p>
      <More at={text.at}>
        <p className="pb-2 text-lg">{words.chat.ownCopy}</p>
        <RemoveMessage ask={words.family.sayRemove} busy={busy} onRemove={onRemove} />
        {children}
      </More>
    </div>
  );
}

function Theirs({ answer, name, busy, onRemove }: { answer: Answer; name: string } & Removing) {
  const words = useWords();
  const t = words.family;
  const said = answer.shown ?? answer.text;
  return (
    <div className="flex flex-col items-start gap-1">
      <p lang={langOf(said)} className={`${bubble} rounded-bl-md bg-white shadow-sm`}>
        <span className="sr-only">{name}: </span>
        {answer.broken ? <Broken /> : said}
      </p>
      {answer.urgent && <p className="text-lg font-semibold text-danger">{t.sayUrgent}</p>}
      <More at={answer.at} state={answer.shown ? t.sayOwnWords : undefined}>
        {answer.shown && (
          <p lang={langOf(answer.text)} className="pb-2 text-lg whitespace-pre-wrap wrap-anywhere">
            {answer.text}
          </p>
        )}
        <RemoveMessage
          ask={words.chat.removeAnswer}
          warning={answer.urgent && words.chat.mayBeHelp}
          busy={busy}
          onRemove={onRemove}
        />
      </More>
    </div>
  );
}

/** The line under a message, which opens to what else there is. */
function More({ at, state, children }: { at: string; state?: string; children: React.ReactNode }) {
  const words = useWords();
  return (
    <details className="group max-w-full">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 text-lg text-muted focus-visible:outline-4 focus-visible:outline-foreground [&::-webkit-details-marker]:hidden">
        {clockIn(ownZone(), new Date(at), words)}
        {state && ` · ${state}`}
        <span className="group-open:rotate-90">
          <Chevron />
        </span>
      </summary>
      <div className="pt-1 pb-2">{children}</div>
    </details>
  );
}

/** What the AI wrote. It goes to nobody else, and it looks like no message. */
function OnlyYou({
  card,
  person,
  open,
  onForgotten,
}: {
  card: Card;
  person: Person;
  open: boolean;
  onForgotten: () => void;
}) {
  const words = useWords();
  const { recap } = card;
  return (
    <details
      open={open}
      data-tour={open ? "recap" : undefined}
      className="group rounded-2xl border-2 border-dashed border-foreground/40 bg-background px-4 py-2"
    >
      {/* It stays in sight over a long one, so that nobody takes the end of it for a message. */}
      <summary className="sticky -top-3 -mx-3 flex min-h-14 cursor-pointer list-none items-center gap-3 bg-background px-3 py-1 focus-visible:outline-4 focus-visible:outline-foreground [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-xl font-semibold">{words.chat.recap}</span>
          <span className="block text-lg font-semibold text-accent">{words.chat.onlyYou}</span>
          <span className={`block ${hint}`}>
            {clockIn(ownZone(), new Date(card.at), words)}
            {recap.is_sample && ` · ${words.person.sample}`}
            {recap.incoming && ` · ${words.line.rang}`}
          </span>
        </span>
        <span className="text-muted group-open:rotate-90">
          <Chevron />
        </span>
      </summary>
      <div className="pt-3 pb-2">
        <RecapBody
          recap={recap}
          person={person.name}
          past
          callId={recap.id}
          personId={person.id}
          onForgotten={onForgotten}
        />
      </div>
    </details>
  );
}

function Talked() {
  const words = useWords();
  return (
    <p className="self-center rounded-full bg-background px-5 py-2 text-center text-lg font-semibold">
      {words.chat.talked}
    </p>
  );
}

/** In the place of the words of one that can't be opened. The rest, and deleting it, still work. */
function Broken() {
  const words = useWords();
  return (
    <span lang={htmlLang(words.language)} className="italic">
      {words.texts.broken}
    </span>
  );
}
