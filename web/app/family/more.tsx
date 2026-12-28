"use client";

import { useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/avatar";
import { familyLink, type Hosting } from "@/lib/family/kept";
import type { Place } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";
import { type Language, LANGUAGES } from "@/lib/languages";
import { inPhoneApp, tellApp } from "@/lib/phone-app";
import { chip, danger, heading, label, secondary } from "@/lib/ui";
import { type Size, SIZES } from "./captions";
import { LanguageField } from "./language-field";
import { colourOf, MicOff } from "./who-is-here";

type Props = {
  words: FamilyWords;
  language: Language;
  myName: string;
  places: Place[];
  size: Size;
  onSize: (size: Size) => void;
  /** Only for whoever made the link. */
  host: Hosting | null;
  /** Somebody sent the AI away. Whoever made the link may bring it back. */
  sentAway: boolean;
  onSpeak: (language: Language) => Promise<void>;
  onBringBack: () => Promise<void>;
  onNewLink: (code: string) => void;
  onEnded: () => void;
  onClose: () => void;
};

type Asking = "back" | "end" | { out: Place } | null;

/** Everything that isn't needed every minute, on a page of its own over the call. */
export function More(props: Props) {
  const { words: t, language, myName, places, size, onSize, host, sentAway, onSpeak, onBringBack, onNewLink, onEnded, onClose } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const [asking, setAsking] = useState<Asking>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [isNew, setIsNew] = useState(false);

  useEffect(() => {
    const own = dialog.current;
    own?.showModal();
    return () => own?.close();
  }, []);

  async function run(work: () => Promise<unknown>, otherwise = t.didntWork) {
    setBusy(true);
    setProblem(null);
    try {
      await work();
      setAsking(null);
    } catch {
      setProblem(otherwise);
    } finally {
      setBusy(false);
    }
  }

  const asHost = <T,>(path: string) =>
    fetchAsHost<T>(`/api/family/${host?.id}${path}`, host?.host_key ?? "");

  async function takeOut({ identity }: Place) {
    const { code } = await asHost<{ code: string }>(`/people/${encodeURIComponent(identity)}`);
    onNewLink(code);
    setIsNew(true);
    setCopied(false);
  }

  async function end() {
    await asHost("");
    onEnded();
  }

  async function shareLink() {
    const link = familyLink(host?.code ?? "", window.location.href);
    if (inPhoneApp()) return tellApp({ type: "share", text: link });
    if (typeof navigator.share === "function") {
      try {
        return await navigator.share({ url: link });
      } catch (reason) {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
      }
    }
    await navigator.clipboard.writeText(link);
    setCopied(true);
  }

  const question = (ask: string, yes: string, work: () => Promise<unknown>) => (
    <Question words={t} ask={ask} yes={yes} busy={busy} onNo={() => setAsking(null)} onYes={() => void run(work)} />
  );

  const present = places.filter((one) => one.here);
  return (
    <dialog
      ref={dialog}
      aria-labelledby="more-title"
      onClose={onClose}
      className="m-0 h-dvh max-h-none w-full max-w-none bg-background p-0 text-foreground md:m-auto md:h-auto md:max-h-[90dvh] md:max-w-md md:rounded-3xl"
    >
      <div className="mx-auto flex w-full max-w-md flex-col gap-7 px-5 pb-10">
        <div className="sticky top-0 z-10 -mx-5 flex items-center justify-between gap-3 bg-background px-5 py-3">
          <h2 id="more-title" className={`${heading} min-w-0`}>
            {t.more}
          </h2>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className="min-h-12 shrink-0 rounded-full border-2 border-foreground/20 bg-white px-5 text-lg font-semibold"
          >
            {t.close}
          </button>
        </div>
        {problem && (
          <p role="alert" className="text-xl text-danger">
            {problem}
          </p>
        )}

        <fieldset className="flex flex-col gap-2">
          <legend className={`${label} mb-2`}>{t.size}</legend>
          <div className="flex flex-wrap gap-2">
            {SIZES.map((one) => (
              <label key={one} className={chip}>
                <input
                  type="radio"
                  name="size"
                  checked={size === one}
                  onChange={() => onSize(one)}
                  className="absolute inset-0 cursor-pointer opacity-0"
                />
                {t.sizes[one]}
              </label>
            ))}
          </div>
        </fieldset>

        <LanguageField
          words={t}
          value={language}
          disabled={busy}
          onChange={(wanted) => void run(() => onSpeak(wanted), t.languageFailed)}
        />
        <p className="text-lg text-muted">{t.headphones}</p>

        <section className="flex flex-col gap-4">
          <h3 className={heading}>{t.everyone(present.length + 1)}</h3>
          <ul className="flex flex-col gap-4">
            <Row name={`${myName} (${t.you})`} colour={-1} language={language} />
            {present.map((one) => (
              <li key={one.identity} className="flex flex-col gap-2">
                <Row as="div" name={one.name} colour={colourOf(one.identity)} language={one.language} muted={one.muted ? t.micOff : undefined} />
                {host &&
                  (typeof asking === "object" && asking?.out.identity === one.identity ? (
                    question(t.takeOutAsk(one.name), t.takeOut(one.name), () => takeOut(one))
                  ) : (
                    <button
                      type="button"
                      className="min-h-12 self-start rounded-full border-2 border-foreground/20 px-4 text-lg"
                      onClick={() => setAsking({ out: one })}
                    >
                      {t.takeOut(one.name)}
                    </button>
                  ))}
              </li>
            ))}
          </ul>
        </section>

        {host && (
          <div className="flex flex-col gap-3">
            {isNew && (
              <p role="status" className="border-l-4 border-accent pl-3 text-xl">
                {t.newLink}
              </p>
            )}
            <button type="button" className={secondary} onClick={() => void run(shareLink)}>
              {copied ? t.copied : t.sendLink}
            </button>
          </div>
        )}
        {host &&
          sentAway &&
          (asking === "back" ? (
            question(t.bringBackAsk, t.bringBackYes, onBringBack)
          ) : (
            <button type="button" className={secondary} onClick={() => setAsking("back")}>
              {t.bringBack}
            </button>
          ))}
        {host &&
          (asking === "end" ? (
            question(t.endAsk, t.endYes, end)
          ) : (
            <button type="button" className={`${secondary} text-danger`} onClick={() => setAsking("end")}>
              {t.endAll}
            </button>
          ))}
      </div>
    </dialog>
  );
}

/** Asks once more. The safe answer comes first, so that a double tap can't do anything. */
export function Question({
  words: t,
  ask,
  yes,
  busy,
  onNo,
  onYes,
}: {
  words: FamilyWords;
  ask: string;
  yes: string;
  busy?: boolean;
  onNo: () => void;
  onYes: () => void;
}) {
  return (
    <div role="group" aria-label={ask} className="flex w-full flex-col gap-3 rounded-2xl border-2 border-danger bg-background p-4">
      <p role="status" className="text-xl font-semibold">
        {ask}
      </p>
      <button type="button" disabled={busy} className={secondary} onClick={onNo}>
        {t.no}
      </button>
      <button type="button" disabled={busy} className={danger} onClick={onYes}>
        {yes}
      </button>
    </div>
  );
}

function Row({
  as: Tag = "li",
  name,
  colour,
  language,
  muted,
}: {
  as?: "li" | "div";
  name: string;
  colour: number;
  language: Language | null;
  muted?: string;
}) {
  return (
    <Tag className="flex items-center gap-3">
      <Avatar id={Math.abs(colour)} name={name} />
      <span className="min-w-0 flex-1">
        <span className="block text-xl font-semibold wrap-anywhere">{name}</span>
        <span className="block text-lg text-muted">{language && LANGUAGES[language].own}</span>
      </span>
      {muted && (
        <span className="shrink-0 text-muted">
          <MicOff className="size-7" />
          <span className="sr-only">{muted}</span>
        </span>
      )}
    </Tag>
  );
}

/** The host's key goes in a header and never into an address, which ends up in logs. */
async function fetchAsHost<T>(path: string, key: string): Promise<T> {
  const response = await fetch(path, { method: "DELETE", headers: { "X-Host-Key": key } });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.status === 204 ? (undefined as T) : response.json();
}
