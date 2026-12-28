"use client";

import { useEffect, useRef, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang, langOf } from "@/lib/languages";
import type { Person } from "@/lib/people";
import { dayAndMonth, ownZone } from "@/lib/times";
import { heading, hint, secondary } from "@/lib/ui";
import { Chevron } from "./chevron";
import { LoadFailed } from "./load-failed";
import { type Recap, RecapBody } from "./recap-body";
import { useWords } from "./screens";
import { VoiceMessage } from "./voice-message";
import { WriteText } from "./write-text";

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
};
type Answer = {
  kind: "answer";
  at: string;
  /** Of the message it belongs to. */
  id: string;
  text: string;
  shown: string | null;
  urgent: boolean;
};
type Card = {
  kind: "recap";
  at: string;
  recap: Recap & { id: string; is_sample: boolean; incoming: boolean };
};
type Entry = Sent | Answer | Card | { kind: "talked"; at: string };
/** Oldest first. `help`: they may need it, so it stands above the chat. */
export type ChatPart = { entries: Entry[]; more: boolean; help: Answer | null };

type Props = {
  person: Person;
  /** Changes when the two have talked, so that the chat is read again. */
  version: string;
  /** What stands between a call for help and the chat: their yes, a stop, and the call button. */
  children: React.ReactNode;
};

/** The chat under what matters more than it. Where it is switched off, only that. */
export function ChatBelow({ on, ...props }: Props & { on?: boolean }) {
  return on ? <Chat {...props} /> : props.children;
}

/** Everything between the user and one person in one place, on that person's page. */
function Chat({ person, version, children }: Props) {
  const words = useWords();
  const t = words.chat;
  const path = `/api/people/${person.id}/chat?timezone=${encodeURIComponent(ownZone())}`;
  const { data, failed, reload } = useLoad<ChatPart>(path);
  /** What was asked for before the newest part, and whether there is still more. */
  const [older, setOlder] = useState<ChatPart | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const read = useRef(version);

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

  async function run(change: () => Promise<void>) {
    setBusy(true);
    setError(false);
    try {
      await change();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  const entries = [...(older?.entries ?? []), ...(data?.entries ?? [])];
  const more = (older ?? data)?.more;
  const newestCard = entries.findLast((one) => one.kind === "recap");

  const showOlder = () =>
    run(async () => {
      const before = encodeURIComponent(entries[0].at);
      const found = await api<ChatPart>(`${path}&before=${before}`);
      setOlder({ ...found, entries: [...found.entries, ...(older?.entries ?? [])] });
    });

  const remove = (id: string) =>
    run(async () => {
      await api(`/api/people/${person.id}/messages/${id}`, { method: "DELETE" });
      readAgain();
    });

  return (
    <>
      {data?.help && <NeedsHelp answer={data.help} />}
      {children}
      <section className="flex flex-col gap-3">
        <h2 className={heading}>{t.title}</h2>
        {!data && failed && <LoadFailed error={failed} onRetry={reload} />}
        {data && !entries.length && <p className={hint}>{t.empty}</p>}
        {entries.some((one) => one.kind === "recap" && one.recap.is_sample) && (
          <p className={hint}>{words.person.samples}</p>
        )}
        {error && (
          <p role="alert" className="text-xl text-danger">
            {words.didntSave}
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
                <li key={`${one.kind} ${one.at}`} className="flex flex-col">
                  {one.kind === "message" && <Mine sent={one} busy={busy} onRemove={remove} />}
                  {one.kind === "answer" && <Theirs answer={one} name={person.name} />}
                  {one.kind === "recap" && (
                    <OnlyYou card={one} name={person.name} open={one === newestCard} />
                  )}
                  {one.kind === "talked" && <Talked at={one.at} />}
                </li>
              ))}
            </ol>
          </div>
        )}
        {!person.cannot_ring && person.is_adult && (
          <WriteText person={person} onSent={readAgain} />
        )}
        <VoiceMessage person={person} inChat onSent={readAgain} />
      </section>
    </>
  );
}

/** Never folded and never scrolled away with the chat. */
function NeedsHelp({ answer }: { answer: Answer }) {
  const words = useWords();
  const said = answer.shown ?? answer.text;
  return (
    <section data-urgent className="flex flex-col gap-2 rounded-2xl border-2 border-danger px-5 py-4">
      <h2 className={`${heading} text-danger`}>{words.family.sayUrgent}</h2>
      <p lang={langOf(said)} className="text-xl whitespace-pre-wrap wrap-anywhere">
        {said}
      </p>
      <p className={hint}>{dayAndMonth(new Date(answer.at), words)}</p>
    </section>
  );
}

const bubble = "max-w-[88%] rounded-3xl px-4 py-3 text-xl whitespace-pre-wrap wrap-anywhere";

/** Only ever shown as text: nothing in it becomes a link or a part of the page. */
function Mine({ sent, busy, onRemove }: { sent: Sent; busy: boolean; onRemove: (id: string) => void }) {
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
        <button type="button" disabled={busy} className={secondary} onClick={() => onRemove(sent.id)}>
          {t.sayRemove}
        </button>
      </More>
    </div>
  );
}

function Theirs({ answer, name }: { answer: Answer; name: string }) {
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
      {answer.shown ? (
        <More at={answer.at} state={t.sayOwnWords}>
          <p lang={langOf(answer.text)} className="text-lg whitespace-pre-wrap wrap-anywhere">
            {answer.text}
          </p>
        </More>
      ) : (
        <p className={hint}>{dayAndMonth(new Date(answer.at), words)}</p>
      )}
    </div>
  );
}

/** The line under a message, which opens to what else there is. */
function More({ at, state, children }: { at: string; state: string; children: React.ReactNode }) {
  const words = useWords();
  return (
    <details className="group max-w-full">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 text-lg text-muted focus-visible:outline-4 focus-visible:outline-foreground [&::-webkit-details-marker]:hidden">
        {dayAndMonth(new Date(at), words)} · {state}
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
