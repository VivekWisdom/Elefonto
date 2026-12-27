"use client";

import { useState } from "react";
import { api, ApiError, useLoad } from "@/lib/api";
import { htmlLang, type Language, nameInList } from "@/lib/languages";
import type { Style } from "@/lib/people";
import { hint, quiet } from "@/lib/ui";
import { LoadFailed } from "./load-failed";
import { Record } from "./record";
import { useWords } from "./screens";

type Props = { style: Style; onDone: () => void; onCancel?: () => void; without?: () => void };
type ToRead = { text: string; ticket: string };

/**
 * The ticked box, then a text to read aloud: that it's their own voice, that they agree, and three
 * new words. The copy is made from this recording and no other, so the voice that is copied is the
 * one that agrees.
 */
export function RecordStyle({ style, onDone, onCancel, without }: Props) {
  const words = useWords();
  const t = words.recordStyle;
  const [agreed, setAgreed] = useState(false);
  return (
    <>
      <label className="flex items-start gap-4 text-xl">
        <input
          type="checkbox"
          checked={agreed}
          onChange={(event) => setAgreed(event.target.checked)}
          className="mt-1 size-6 shrink-0 accent-accent"
        />
        <span className="min-w-0">{words.voiceConsent.agree}</span>
      </label>
      {agreed ? (
        <ReadAloud style={style} onDone={onDone} onCancel={onCancel} without={without} />
      ) : (
        onCancel && (
          <button type="button" onClick={onCancel} className={quiet}>
            {words.cancel}
          </button>
        )
      )}
      {agreed && <p className={hint}>{t.anything}</p>}
      {agreed && <p className={hint}>{words.voiceConsent.keepTime}</p>}
    </>
  );
}

function ReadAloud({ style, onDone, onCancel, without }: Props) {
  const words = useWords();
  const t = words.recordStyle;
  const [language, setLanguage] = useState<Language>(words.language);
  const { data, failed, reload } = useLoad<ToRead>(`/api/me/voice-text?language=${language}`);
  // They may read another language more easily than the one of their screens.
  const others = [...new Set([words.language, "hi", "en"] as const)].filter((one) => one !== language);
  if (!data) return failed && <LoadFailed error={failed} onRetry={reload} />;
  return (
    <>
      <p className="text-xl font-semibold">{t[style]}</p>
      <p className="text-xl">{words.voiceConsent.read}</p>
      <p
        lang={htmlLang(language)}
        className="border-l-4 border-accent pl-4 text-2xl leading-relaxed font-semibold"
      >
        {data.text}
      </p>
      <div className="flex flex-wrap gap-x-6">
        {others.map((one) => (
          <button
            key={one}
            type="button"
            lang={htmlLang(one)}
            onClick={() => setLanguage(one)}
            className={quiet}
          >
            {nameInList(one)}
          </button>
        ))}
      </div>
      <Record
        seconds={28}
        start={t.start}
        save={t.save}
        saving={t.saving}
        onCancel={onCancel}
        without={without}
        onSave={async (clip) => {
          const asked = new URLSearchParams({ agreed: "true", ticket: data.ticket });
          try {
            await api(`/api/me/voices/${style}?${asked}`, { method: "PUT", body: clip });
          } catch (reason) {
            if (reason instanceof ApiError && reason.code === "no_consent") reload(); // new words
            throw reason;
          }
          onDone();
        }}
      />
    </>
  );
}
