"use client";

import { useEffect, useRef, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang, langOf } from "@/lib/languages";
import { watchScreen } from "@/lib/on-screen";
import type { Person } from "@/lib/people";
import { clockIn, dayAndMonth, ownZone } from "@/lib/times";
import { heading, hint, secondary } from "@/lib/ui";
import { Chevron } from "./chevron";
import { LoadFailed } from "./load-failed";
import { type Recap, RecapBody } from "./recap-body";
import { RemoveMessage } from "./remove-message";
import { useMe, useWords } from "./screens";
import { maySend, VoiceMessage } from "./voice-message";
import { WriteDirectly } from "./write-directly";
import { WriteText } from "./write-text";

const LOOK_MS = 5_000;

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
};
/** Between two accounts. Each has their own copy, and neither learns whether it was read. */
export type Text = { kind: "text"; at: string; id: string; text: string; mine: boolean };
type Card = {
  kind: "recap";
  at: string;
  recap: Recap & { id: string; is_sample: boolean; incoming: boolean };
};
type Entry = Sent | Answer | Text | Card | { kind: "talked"; at: string };
/** Oldest first. */
export type ChatPart = { entries: Entry[]; more: boolean };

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
  const paused = useMe()?.paused?.includes("chat");
  const path = `/api/people/${person.id}/chat?timezone=${encodeURIComponent(ownZone())}`;
  const { data, failed, reload } = useLoad<ChatPart>(path);
  /** What was asked for before the newest part, and whether there is still more. */
  const [older, setOlder] = useState<ChatPart | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const read = useRef(version);
  /** Texts that came or were sent since the chat was read. */
  const [news, setNews] = useState<Text[]>([]);
  /** Goes up when something is deleted: what was asked for before that may still have it. */
  const deleted = useRef(0);
  const direct = person.connection === "on";

  function readAgain() {
    setOlder(null);
    reload();
  }

  useEffect(() => {
    if (read.current === version) return;
    read.current = version;
    setOlder(null);
    reload();
  }, [version, reload]);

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

  const had = [...(older?.entries ?? []), ...(data?.entries ?? [])];
  const known = new Set(had.map((one) => one.kind === "text" && one.id));
  const entries = [...had, ...news.filter((one) => !known.has(one.id))].sort(
    (one, other) => Date.parse(one.at) - Date.parse(other.at),
  );
  const more = (older ?? data)?.more;
  const newestCard = entries.findLast((one) => one.kind === "recap");

  const showOlder = () =>
    run(async () => {
      const before = encodeURIComponent(entries[0].at);
      const found = await api<ChatPart>(`${path}&before=${before}`);
      setOlder({ ...found, entries: [...found.entries, ...(older?.entries ?? [])] });
    }, t.olderFailed);

  const add = (found: Text[]) =>
    setNews((now) => {
      const all = new Set(now.map((one) => one.id));
      const fresh = found.filter((one) => !all.has(one.id));
      return fresh.length ? [...now, ...fresh] : now;
    });

  const place = useWhileSeen(direct && data !== null, async () => {
    const before = deleted.current;
    const after = entries.length ? `?after=${encodeURIComponent(entries[entries.length - 1].at)}` : "";
    const found = await api<Text[]>(`/api/people/${person.id}/chat/texts${after}`);
    if (before === deleted.current) add(found);
  });

  /** One of them, or everything if there is no `which`. */
  const remove = (which = "") =>
    run(async () => {
      await api(`/api/people/${person.id}${which || "/chat"}`, { method: "DELETE" });
      deleted.current += 1;
      setNews([]);
      readAgain();
      onRemoved();
    }, words.didntSave);

  return (
    <>
      {children}
      <section ref={place} className="flex flex-col gap-3">
        <h2 className={heading}>{t.title}</h2>
        {!data && failed && <LoadFailed error={failed} onRetry={reload} />}
        {data && !entries.length && <p className={hint}>{t.empty}</p>}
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
            className="flex max-h-[70dvh] flex-col-reverse overflow-y-auto rounded-3xl border-2 border-foreground/10 bg-foreground/5 p-3 focus-visible:outline-4 focus-visible:outline-foreground"
          >
            <ol className="flex flex-col gap-4">
              {more && (
                <li>
                  <button type="button" disabled={busy} className={secondary} onClick={showOlder}>
                    {t.older}
                  </button>
                </li>
              )}
              {entries.map((one) => (
                <li key={`${one.kind} ${"id" in one ? one.id : ""} ${one.at}`} className="flex flex-col">
                  {one.kind === "message" && (
                    <Mine sent={one} busy={busy} onRemove={() => remove(`/messages/${one.id}`)} />
                  )}
                  {one.kind === "answer" && (
                    <Theirs
                      answer={one}
                      name={person.name}
                      busy={busy}
                      onRemove={() => remove(`/messages/${one.id}/answer`)}
                    />
                  )}
                  {one.kind === "text" && (
                    <Direct
                      text={one}
                      name={person.name}
                      busy={busy}
                      onRemove={() => remove(`/chat/texts/${one.id}`)}
                    />
                  )}
                  {one.kind === "recap" && (
                    <OnlyYou card={one} name={person.name} open={one === newestCard} />
                  )}
                  {one.kind === "talked" && <Talked at={one.at} />}
                </li>
              ))}
            </ol>
          </div>
        )}
        {maySend(person) &&
          !paused &&
          (direct ? (
            <>
              <p className={hint}>{t.noAi}</p>
              <WriteDirectly person={person} onSent={(sent) => add([sent])} />
            </>
          ) : (
            <WriteText person={person} onSent={readAgain} />
          ))}
        <VoiceMessage person={person} inChat onSent={readAgain} />
        {entries.some((one) => ["message", "answer", "text"].includes(one.kind)) && (
          // As far down as "Send" is high: that goes once a text is sent, and a second tap there
          // must not land here.
          <div className="mt-16 flex flex-col">
            <RemoveMessage
              small
              ask={t.removeAll}
              warning={[
                t.removeAllWarning,
                entries.some((one) => one.kind === "text") && t.ownCopy,
                entries.some((one) => "urgent" in one && one.urgent) && t.removeHelp,
              ]
                .filter(Boolean)
                .join(" ")}
              busy={busy}
              onRemove={() => remove()}
            />
          </div>
        )}
      </section>
    </>
  );
}

/** Calls `look` now and every few seconds, only while the element is on the screen and in sight. */
function useWhileSeen(on: boolean, look: () => Promise<void>) {
  const place = useRef<HTMLElement>(null);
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
        {sent.text}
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
function Direct({ text, name, busy, onRemove }: { text: Text; name: string } & Removing) {
  const words = useWords();
  const [side, looks] = text.mine
    ? ["items-end", "rounded-br-md bg-accent text-white"]
    : ["items-start", "rounded-bl-md bg-white shadow-sm"];
  return (
    <div className={`flex flex-col gap-1 ${side}`}>
      <p lang={langOf(text.text)} className={`${bubble} ${looks}`}>
        <span className="sr-only">{text.mine ? words.thread.you : name}: </span>
        {text.text}
      </p>
      <More at={text.at} state={clockIn(ownZone(), new Date(text.at), words)}>
        <p className="pb-2 text-lg">{words.chat.ownCopy}</p>
        <RemoveMessage ask={words.family.sayRemove} busy={busy} onRemove={onRemove} />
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
        {said}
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
        {dayAndMonth(new Date(at), words)}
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
function OnlyYou({ card, name, open }: { card: Card; name: string; open: boolean }) {
  const words = useWords();
  const { recap } = card;
  return (
    <details
      open={open}
      className="group rounded-2xl border-2 border-dashed border-foreground/40 bg-background px-4 py-2"
    >
      {/* It stays in sight over a long one, so that nobody takes the end of it for a message. */}
      <summary className="sticky -top-3 -mx-3 flex min-h-14 cursor-pointer list-none items-center gap-3 bg-background px-3 py-1 focus-visible:outline-4 focus-visible:outline-foreground [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-xl font-semibold">{words.chat.recap}</span>
          <span className="block text-lg font-semibold text-accent">{words.chat.onlyYou}</span>
          <span className={`block ${hint}`}>
            {dayAndMonth(new Date(card.at), words)}
            {recap.is_sample && ` · ${words.person.sample}`}
            {recap.incoming && ` · ${words.line.rang}`}
          </span>
        </span>
        <span className="text-muted group-open:rotate-90">
          <Chevron />
        </span>
      </summary>
      <div className="pt-3 pb-2">
        <RecapBody recap={recap} person={name} past callId={recap.id} />
      </div>
    </details>
  );
}

function Talked({ at }: { at: string }) {
  const words = useWords();
  return (
    <p className="self-center rounded-full bg-background px-5 py-2 text-center text-lg font-semibold">
      {words.chat.talked} · {dayAndMonth(new Date(at), words)}
    </p>
  );
}
