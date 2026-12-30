"use client";

import Link from "next/link";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { KeepSpace } from "@/components/keep-space";
import { UnusedTold } from "@/components/unused-told";
import { WordsKept } from "@/components/words-kept";
import { useMayHaveWords } from "@/components/keep-words";
import { OwnHours } from "@/components/own-hours";
import { Record } from "@/components/record";
import { useWords } from "@/components/screens";
import { accountWords, canWrite } from "@/lib/people";
import { AgreeToTerms } from "@/components/agree-to-terms";
import { heading, hint, primary, title } from "@/lib/ui";
import type { StepProps } from "./setup-screen";

/** Shown before anything is typed, so nobody finds out afterwards. */
export function Kept({ me, next }: StepProps) {
  const words = useWords();
  const t = words.setupKept;
  const mayHaveWords = useMayHaveWords(me);
  return (
    <>
      <div className="flex flex-1 flex-col gap-6">
        <h1 className={title}>{t.title}</h1>
        <section className="flex flex-col gap-2">
          <h2 className={heading}>{t.kept}</h2>
          <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
            <li>{t.details}</li>
            <li>{t.notes}</li>
            <li>{t.voice}</li>
          </ul>
          <WordsKept me={me} always />
          <UnusedTold me={me} />
        </section>
        <section className="flex flex-col gap-2">
          <h2 className={heading}>{t.notKept}</h2>
          <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
            <li>{mayHaveWords ? words.kept.recordings : t.recordings}</li>
            <li>{t.secrets}</li>
          </ul>
        </section>
        <p className="text-xl">{me.is_visitor && !me.is_judge ? t.visitor : t.owner}</p>
        <p className={hint}>
          {t.who}{" "}
          <Link href="/privacy" className="underline underline-offset-4">
            {t.privacy}
          </Link>
        </p>
        <AgreeToTerms />
      </div>
      <button type="button" onClick={next} className={primary}>
        {words.next}
      </button>
    </>
  );
}

/** A blocked microphone breaks the recording and every live call, so find out here. */
export function Sound({ next }: StepProps) {
  const words = useWords();
  const t = words.setupSound;
  return (
    <div className="flex flex-1 flex-col gap-6">
      <h1 className={title}>{t.title}</h1>
      <p className="text-xl">{t.text}</p>
      <Record
        seconds={4}
        start={t.start}
        save={t.works}
        saving={words.oneMoment}
        onSave={async () => next()}
        without={next}
      />
      <Fold title={words.declutter.help}>
        <p className="text-xl">{t.hint}</p>
      </Fold>
    </div>
  );
}

/** Skipping it leaves any time. */
export function Hours({ next, me }: StepProps) {
  const words = useWords();
  return (
    <div className="flex flex-1 flex-col gap-5">
      <h1 className={title}>{words.account.hours}</h1>
      <OwnHours save={words.next} onSaved={next} />
      <Fold title={words.declutter.help}>
        <p className="text-xl">{accountWords(words, canWrite(me)).hoursAbout}</p>
      </Fold>
    </div>
  );
}

export function Ready({ me, next }: StepProps) {
  const t = useWords().setupReady;
  return (
    <>
      <div className="flex flex-1 flex-col gap-5">
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.text}</p>
        <KeepSpace me={me} />
      </div>
      <Foot>
        <button type="button" onClick={next} className={primary}>
          {t.go}
        </button>
      </Foot>
    </>
  );
}
