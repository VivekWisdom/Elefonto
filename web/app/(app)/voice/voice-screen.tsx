"use client";

import { type FormEvent, useState } from "react";
import { Back } from "@/components/back";
import { above, Column, Columns, sheet } from "@/components/columns";
import { Confirm } from "@/components/confirm";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { RecordStyle } from "@/components/record-style";
import { useWords } from "@/components/screens";
import { SpeaksOf } from "@/components/speaks-of";
import { api, explain, loadSound, useLoad } from "@/lib/api";
import { htmlLang } from "@/lib/languages";
import { lastWins } from "@/lib/last-wins";
import { type Me, openingFor, type Person, type SpeaksAs, type Style } from "@/lib/people";
import { field, heading, hint, label, quiet, secondary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";

const saveSpeaksAs = lastWins<SpeaksAs>((speaks_as) =>
  api("/api/me", { method: "PATCH", json: { speaks_as } }),
);

/** Below a line of text on a wide screen, no wider than its words. */
const narrow = "wide:w-auto! wide:self-start wide:px-8";

/** Worked out while showing it, so that it follows a change of language. */
type Say = (t: Words) => string;

export function VoiceScreen() {
  const words = useWords();
  const t = words.voice;
  const { data: me, failed, reload } = useLoad<Me>("/api/me");
  const { data: people } = useLoad<Person[]>("/api/people");
  const [recording, setRecording] = useState<Style | null>(null);
  const [heard, setHeard] = useState<{ style: Style; url: string } | null>(null);
  /** What they just chose, before our server has it. */
  const [speaksAs, setSpeaksAs] = useState<SpeaksAs>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ reason: unknown; otherwise: Say } | null>(null);

  if (!me) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;

  // Written for the same person that "Hear it" speaks to.
  const openings = me.styles.map((one) => ({ ...one, ...openingFor(one, me, people?.[0]) }));

  async function send(change: () => Promise<void>, otherwise: Say) {
    setBusy(true);
    setError(null);
    try {
      await change();
    } catch (reason) {
      setError({ reason, otherwise });
    } finally {
      setBusy(false);
    }
  }

  function rename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name");
    void send(async () => {
      await api("/api/me", { method: "PATCH", json: { name } });
      setHeard(null);
      reload();
    }, (t) => t.yourNameDidntSave);
  }

  function speakAs(speaks_as: SpeaksAs) {
    setSpeaksAs(speaks_as);
    void send(async () => {
      try {
        await saveSpeaksAs(speaks_as);
      } catch (reason) {
        setSpeaksAs(undefined); // it must not look saved
        throw reason;
      } finally {
        reload(); // an earlier choice may be saved, even if the last one isn't
      }
    }, (t) => t.didntSave);
  }

  function hear(style: Style) {
    const person = people?.[0];
    if (!person) return;
    void send(async () => {
      const url = await loadSound(`/api/me/voices/${style}/opening?person_id=${person.id}`);
      if (heard) URL.revokeObjectURL(heard.url);
      setHeard({ style, url });
    }, (t) => t.openingFailed);
  }

  return (
    <Columns className="wide:gap-y-6">
      <header className={`flex flex-col gap-2 ${above}`}>
        <Back to="/settings">{words.nav.settings}</Back>
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl text-muted">{me.can_send_messages ? words.family.voiceAbout : t.about}</p>
        {me.is_visitor && <p className={hint}>{t.aboutCopy}</p>}
      </header>

      {/* Who they are: first on a phone, and beside the recordings on a wide screen. */}
      <Column className={`wide:order-last ${sheet}`}>
        <form key={me.name} onSubmit={rename} className="flex flex-col gap-2">
          <label htmlFor="name" className={label}>
            {t.name}
          </label>
          <div className="flex gap-3 wide:flex-wrap wide:*:first:min-w-40 wide:*:first:flex-1">
            <input
              id="name"
              name="name"
              required
              maxLength={40}
              defaultValue={me.name}
              autoComplete="off"
              className={field}
            />
            <button type="submit" disabled={busy} className={`${secondary} w-auto! whitespace-nowrap`}>
              {words.save}
            </button>
          </div>
        </form>

        {me.can_send_messages && (
          <SpeaksOf value={speaksAs === undefined ? me.speaks_as : speaksAs} onChange={speakAs} />
        )}
      </Column>

      <Column>

        {error && (
          <p role="alert" className="text-xl text-danger">
            {explain(error.reason, error.otherwise(words), words)}
          </p>
        )}

        {me.voice_reported === "deleted" && (
          <p className="border-l-4 border-danger pl-4 text-xl">{t.reported}</p>
        )}
        {me.voice_reported === "blocked" ? (
          <p className="border-l-4 border-danger pl-4 text-xl">{t.blocked}</p>
        ) : (
          <section className={`flex flex-col gap-2 ${sheet}`}>
            <h2 className={heading}>{t.ways}</h2>
            <p className={hint}>{t.waysHint}</p>
            <ul className="flex flex-col divide-y divide-foreground/10">
              {openings.map(({ style, recorded, lang, text }) => (
                <li key={style} className="flex flex-col gap-3 py-6">
                  <h3 className="text-2xl font-semibold">{words.styles[style]}</h3>
                  <p lang={htmlLang(lang)} className="text-xl">
                    “{text}”
                  </p>
                  {heard?.style === style && (
                    <audio
                      controls
                      autoPlay
                      src={heard.url}
                      className="w-full"
                      aria-label={t.openingIn(words.styles[style].toLowerCase())}
                    />
                  )}
                  {recording === style ? (
                    <RecordStyle
                      style={style}
                      onCancel={() => setRecording(null)}
                      onDone={() => {
                        setRecording(null);
                        setHeard(null);
                        reload();
                      }}
                    />
                  ) : recorded ? (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => hear(style)}
                        className={`${secondary} ${narrow}`}
                      >
                        {words.hearIt}
                      </button>
                      <div className="flex flex-wrap gap-x-6">
                        <button type="button" onClick={() => setRecording(style)} className={quiet}>
                          {t.recordAgain}
                        </button>
                        <Confirm
                          ask={t.remove}
                          warning={t.removeWarning}
                          confirm={t.remove}
                          busy={busy}
                          onConfirm={() =>
                            send(async () => {
                              await api(`/api/me/voices/${style}`, { method: "DELETE" });
                              setHeard(null);
                              reload();
                            }, (t) => t.voice.removeFailed)
                          }
                        />
                      </div>
                    </>
                  ) : (
                    <button type="button" onClick={() => setRecording(style)} className={`${secondary} ${narrow}`}>
                      {t.recordOne(words.styles[style].toLowerCase())}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </Column>
    </Columns>
  );
}
