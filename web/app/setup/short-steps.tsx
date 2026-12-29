"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnswerHint, PracticeLanguage, usePracticeLanguage } from "@/components/call-language";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { KeepSpace } from "@/components/keep-space";
import { WordsKept } from "@/components/words-kept";
import { useMayHaveWords } from "@/components/keep-words";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { OwnHours } from "@/components/own-hours";
import { Record } from "@/components/record";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { accountWords, canWrite, type Person } from "@/lib/people";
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

/** A blocked microphone breaks the recording and the practice call, so find out here. */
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

export function Practice({ me }: StepProps) {
  const words = useWords();
  const t = words.setupPractice;
  const router = useRouter();
  const { data: people, failed, reload } = useLoad<Person[]>("/api/people");
  const person = people?.find((one) => one.is_practice);
  const practice = usePracticeLanguage(person, reload);
  if (!person) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <>
      <div className="flex flex-1 flex-col gap-5">
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.text(person.name)}</p>
        <PracticeLanguage practice={practice} offered={me.call_languages} />
        <Fold title={words.declutter.help}>
          <ol className="flex list-decimal in-[[lang=bn]]:[list-style-type:bengali] flex-col gap-2 pl-6 text-xl">
            <li>{t.ringThem}</li>
            <li>
              <AnswerHint person={person.name} language={practice.language} />
            </li>
            <li>{t.joinOrNot}</li>
          </ol>
          <p className={hint}>{t.headphones}</p>
        </Fold>
      </div>
      <Foot>
        <button
          type="button"
          disabled={practice.saving}
          onClick={() => router.push("/ring?setup=1")}
          className={primary}
        >
          {t.start}
        </button>
      </Foot>
    </>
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
