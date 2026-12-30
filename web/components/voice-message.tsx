"use client";

import Link from "next/link";
import { useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { ApiError, api, askForSound, explain, useLoad } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { useClip } from "@/lib/clip";
import { goOnHere } from "@/lib/focus";
import { htmlLang, langOf } from "@/lib/languages";
import type { Me, Person, SpeaksAs } from "@/lib/people";
import { dayAndMonth } from "@/lib/times";
import { MESSAGE_PAGE } from "@/lib/to-them";
import { field, hint, label, primary, quiet, secondary } from "@/lib/ui";
import { asksWhoSpeaks, saveAndDraft } from "@/lib/who-speaks";
import type { Words } from "@/lib/words";
import { boxed } from "./columns";
import { Fold } from "./fold";
import { Record } from "./record";
import { RemoveMessage } from "./remove-message";
import { useWords } from "./screens";
import { WhoSpeaks } from "./who-speaks";

export const LONGEST = 300; // as in core/message.py

type Draft = { wrote: string; says: string; language: CallLanguage; back: string | null };
type Sent = {
  id: string;
  wrote: string;
  created_at: string;
  opened_at: string | null;
  answer: string | null;
  answer_shown: string | null;
  urgent: boolean;
};
type Props = {
  person: Person;
  onSent?: () => void;
  /** What they had already typed in the chat. */
  begin?: string;
  /** Opened with the microphone in the chat, so it listens at once if nothing was typed. */
  speaks?: boolean;
};

/** `text`: it was something typed, so the reasons speak of writing and not of calls. */
export function whyItFailed(error: unknown, words: Words, text = false) {
  const t = words.family;
  const detail = error instanceof ApiError ? error.detail : null;
  const known: Record<string, string> = {
    ...words.whyNot,
    ...(text && words.texts.whyNot),
    ...{ no_voice: t.sayNoVoice, not_translated: t.sayNotTranslated, hear_again: t.sayAgain },
    who_speaks: t.sayNotTranslated, // they have just said it, so they aren't asked again
  };
  return (typeof detail === "string" && known[detail]) || explain(error, t.sayFailed, words);
}

/** In a voice or as text: only to a real adult who may be called now. The practice person can have any
 * name, so a link to them could reach someone who never said yes. The server decides it again. */
export const maySend = (person: Person) => !person.cannot_ring && person.is_adult && !person.is_practice;

/** Null where messages in the user's own voice are switched off. */
function useOwnVoice(person: Person) {
  const { data: me } = useLoad<Me>("/api/me");
  if (!me?.can_send_messages) return null;
  return {
    hasVoice: me.styles.some((style) => style.recorded),
    canMake: maySend(person) && !me.paused?.includes("own_voice"),
  };
}

/** Messages in the user's own voice, on the page of someone where there is no chat. */
export function VoiceMessage({ person }: { person: Person }) {
  const voice = useOwnVoice(person);
  return voice && <Section person={person} {...voice} />;
}

/** Whether the chat has a microphone beside its box. */
export const useMaySpeak = (person: Person) => Boolean(useOwnVoice(person)?.canMake);

/** In the chat, in the place of the box, once its microphone was pressed. What was sent is in the chat. */
export function SpeakInChat({ onClose, ...props }: Props & { onClose: () => void }) {
  const words = useWords();
  const voice = useOwnVoice(props.person);
  return (
    <div className="flex flex-col gap-4">
      <h3 ref={goOnHere} tabIndex={-1} className={`${label} outline-none`}>
        {words.family.sayTitle}
      </h3>
      {voice?.canMake && <Make {...props} hasVoice={voice.hasVoice} speaks />}
      <button type="button" className={`${quiet} self-start`} onClick={onClose}>
        {words.back}
      </button>
    </div>
  );
}

function Make({ hasVoice, ...props }: Props & { hasVoice: boolean }) {
  const words = useWords();
  if (hasVoice) return <Compose {...props} />;
  return (
    <>
      <p className="text-xl">{words.family.sayNoVoice}</p>
      <Link href="/voice" className={secondary}>
        {words.voice.title}
      </Link>
    </>
  );
}

function Section({ person, hasVoice, canMake }: Props & { hasVoice: boolean; canMake: boolean }) {
  const words = useWords();
  const t = words.family;
  const path = `/api/people/${person.id}/messages`;
  const { data: sent, reload } = useLoad<Sent[]>(path);
  // Nothing more goes to someone who can't be called. What they answered stays.
  if (!canMake && !sent?.length) return null;
  return (
    // Open by itself once they answered: an answer may ask for help.
    <Fold title={t.sayTitle} open={sent?.some((one) => one.answer || one.urgent)}>
      {canMake && <Make person={person} hasVoice={hasVoice} onSent={reload} />}
      {sent && sent.length > 0 && <SentOnes sent={sent} path={path} onChange={reload} />}
    </Fold>
  );
}

function Compose({ person, onSent, begin = "", speaks }: Props) {
  const words = useWords();
  const t = words.family;
  const path = `/api/people/${person.id}/messages`;
  const clip = useClip();
  const [text, setText] = useState(begin);
  const [atOnce, setAtOnce] = useState(speaks);
  /** While they speak there is only that. The words come with a field to change them in. */
  const [writes, setWrites] = useState(!speaks || Boolean(begin.trim()));
  const [draft, setDraft] = useState<Draft | null>(null);
  const [approval, setApproval] = useState<string | null>(null);
  const [link, setLink] = useState<string | null>(null);
  /** Their words need the form of a man or a woman, and nobody knows which. */
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const askForDraft = () => api<Draft>(`${path}/draft`, { method: "POST", json: { text } });

  function prepare() {
    return run(async () => {
      try {
        setDraft(await askForDraft());
      } catch (reason) {
        if (!asksWhoSpeaks(reason)) throw reason;
        setAsking(true);
      }
    });
  }

  function speakAs(speaks_as: NonNullable<SpeaksAs>) {
    return run(async () => {
      const save = () => api("/api/me", { method: "PATCH", json: { speaks_as } });
      const after = await saveAndDraft(save, askForDraft);
      if ("unsaved" in after) {
        setError(explain(after.unsaved, words.didntSave, words));
        return;
      }
      setAsking(false);
      if ("refused" in after) throw after.refused;
      setDraft(after.draft);
    });
  }

  async function run(change: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await change();
    } catch (reason) {
      setError(whyItFailed(reason, words));
      // What was heard no longer counts, so they can only listen again.
      if (reason instanceof ApiError && reason.detail === "hear_again") forgetSound();
    } finally {
      setBusy(false);
    }
  }

  function forgetSound() {
    clip.clear();
    setApproval(null);
  }

  function changeWords() {
    forgetSound();
    setDraft(null);
    setError(null);
  }

  const problem = error && (
    <p role="alert" className="text-xl text-danger">
      {error}
    </p>
  );

  if (link && draft) {
    return (
      <SendLink
        message={MESSAGE_PAGE[draft.language].invite(person.name)}
        language={draft.language}
        link={link}
        note={t.sayLink}
      />
    );
  }

  if (!draft) {
    return (
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void prepare();
        }}
      >
        {writes && (
          <>
            <p className="text-xl">{t.sayAbout(person.name)}</p>
            <label className="flex flex-col gap-2">
              <span className={label}>{t.sayWords}</span>
              <textarea
                required
                rows={3}
                maxLength={LONGEST}
                value={text}
                onChange={(event) => {
                  setText(event.target.value);
                  setAsking(false); // other words may not need it
                }}
                className={`${field} py-3`}
              />
            </label>
          </>
        )}
        {problem}
        {asking ? (
          <WhoSpeaks busy={busy} onChoose={(who) => void speakAs(who)} />
        ) : text.trim() ? (
          <button type="submit" disabled={busy} className={primary}>
            {busy ? t.sayPreparing : t.sayNext}
          </button>
        ) : (
          <Record
            atOnce
            calm
            now={atOnce}
            onStart={() => setAtOnce(false)}
            seconds={28}
            start={t.saySpeak}
            save={words.save}
            saving={words.calendar.writing}
            onSave={async (said) => {
              const found = await api<{ text: string }>(`${path}/say`, {
                method: "POST",
                body: said,
              });
              setText(found.text);
              setWrites(true);
            }}
          />
        )}
      </form>
    );
  }

  const { wrote, says } = draft;
  const loading = clip.state === "loading";
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className={label}>{t.sayTheirs}</p>
        <p lang={htmlLang(draft.language)} className="border-l-4 border-accent py-1 pl-4 text-xl whitespace-pre-line">
          {says}
        </p>
      </div>
      {draft.back && (
        <div>
          <p className={label}>{t.sayBack}</p>
          <p lang={langOf(draft.back)} className="text-xl whitespace-pre-line">
            {draft.back}
          </p>
        </div>
      )}
      {problem}
      {clip.heard && approval && (
        <button
          type="button"
          disabled={busy}
          className={primary}
          onClick={() =>
            run(async () => {
              const { code } = await api<{ code: string }>(path, {
                method: "POST",
                json: { wrote, says, approval },
              });
              clip.stop();
              // The code sits after the # so that it never reaches a server log.
              setLink(`${window.location.origin}/message?in=${draft.language}#${code}`);
              onSent?.();
            })
          }
        >
          {t.saySend}
        </button>
      )}
      <button
        type="button"
        disabled={busy || loading || clip.state === "playing"}
        className={clip.heard ? secondary : primary}
        onClick={() =>
          run(() =>
            clip.play(async () => {
              const { url, headers } = await askForSound(`${path}/hear`, { wrote, says });
              setApproval(headers.get("X-Approval"));
              return url;
            }),
          )
        }
      >
        {loading ? t.sayPreparing : t.sayHear}
      </button>
      {!clip.heard && <p className={hint}>{t.sayListen}</p>}
      <button type="button" disabled={busy} className={quiet} onClick={changeWords}>
        {t.sayChange}
      </button>
    </div>
  );
}

function SentOnes({ sent, path, onChange }: { sent: Sent[]; path: string; onChange: () => void }) {
  const words = useWords();
  const t = words.family;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function remove(id: string) {
    setBusy(true);
    setError(false);
    try {
      await api(`${path}/${id}`, { method: "DELETE" });
      onChange();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <h3 className={label}>{t.saySent}</h3>
      {error && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      <ul className="flex flex-col divide-y divide-foreground/10">
        {sent.map((one) => (
          <li key={one.id}>
            <details open={one.urgent}>
              <summary className="min-h-14 cursor-pointer py-3 text-xl">
                <span lang={langOf(one.wrote)}>{one.wrote}</span>
                <span className={`block ${one.urgent ? "font-semibold text-danger" : hint}`}>
                  {dayAndMonth(new Date(one.created_at), words)} ·{" "}
                  {one.answer ? t.sayAnswer : one.opened_at ? t.sayHeard : t.sayUnheard}
                </span>
              </summary>
              <div className="flex flex-col items-start gap-2 pb-2 text-xl">
                {one.urgent && <p className="font-semibold text-danger">{t.sayUrgent}</p>}
                {one.answer && (
                  <p lang={langOf(one.answer_shown ?? one.answer)} className="whitespace-pre-line">
                    {one.answer_shown ?? one.answer}
                  </p>
                )}
                {one.answer && one.answer_shown && (
                  <details>
                    <summary className={`${hint} cursor-pointer`}>{t.sayOwnWords}</summary>
                    <p lang={langOf(one.answer)} className="whitespace-pre-line">
                      {one.answer}
                    </p>
                  </details>
                )}
                <RemoveMessage
                  ask={t.sayRemove}
                  warning={one.urgent && words.chat.removeHelp}
                  busy={busy}
                  onRemove={() => remove(one.id)}
                />
              </div>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

type Answered = {
  person_id: number;
  name: string;
  urgent: boolean;
  /** From their own account, and no answer to a message. */
  wrote: boolean;
};

/** On Today: who answered one, or a text, in the last two days, and whose texts wait to be seen. */
export function Answers() {
  const { data: me } = useLoad<Me>("/api/me");
  return me?.can_send_messages || me?.can_chat ? <AnswerList /> : null;
}

function AnswerList() {
  const words = useWords();
  const { data: answers } = useLoad<Answered[]>("/api/messages/answers");
  if (!answers?.length) return null;
  return (
    <ul className={`flex flex-col gap-2 rounded-2xl border-2 border-foreground/20 px-5 py-4 text-xl ${boxed}`}>
      {answers.map(({ person_id, name, urgent, wrote }) => (
        <li key={person_id} data-urgent={urgent || undefined}>
          <p className="font-semibold">{name}</p>
          <p className={urgent ? "font-semibold text-danger" : ""}>
            {urgent
              ? words.family.sayUrgent
              : wrote
                ? words.notify.wrote
                : words.family.answered}
          </p>
          <Link href={`/people/${person_id}`} className={`${quiet} flex items-center`}>
            {words.setupReady.see(name)}
          </Link>
        </li>
      ))}
    </ul>
  );
}
