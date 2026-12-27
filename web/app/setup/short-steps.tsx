"use client";

import Link from "next/link";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { KeepSpace } from "@/components/keep-space";
import { OwnHours } from "@/components/own-hours";
import { MoreWays } from "@/components/practice/more-ways";
import { PracticeCall } from "@/components/practice/practice-call";
import { Record } from "@/components/record";
import { useWords } from "@/components/screens";
import { AgreeToTerms } from "@/components/agree-to-terms";
import { heading, hint, primary, quiet, secondary, title } from "@/lib/ui";
import type { StepProps } from "./setup-screen";

/** Shown before anything is typed, so nobody finds out afterwards. */
export function Kept({ me, next }: StepProps) {
  const words = useWords();
  const t = words.setupKept;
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
        </section>
        <section className="flex flex-col gap-2">
          <h2 className={heading}>{t.notKept}</h2>
          <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
            <li>{me.can_keep_words ? words.kept.recordings : t.recordings}</li>
            <li>{t.secrets}</li>
          </ul>
        </section>
        <p className="text-xl">{me.is_visitor ? t.visitor : t.owner}</p>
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
export function Hours({ next }: StepProps) {
  const words = useWords();
  return (
    <div className="flex flex-1 flex-col gap-5">
      <h1 className={title}>{words.account.hours}</h1>
      <OwnHours save={words.next} onSaved={next} />
      <Fold title={words.declutter.help}>
        <p className="text-xl">{words.account.hoursAbout}</p>
      </Fold>
    </div>
  );
}

/** The recorded one, so that nobody needs a microphone or a free line to see how a call goes. */
export function Practice({ me, next }: StepProps) {
  const words = useWords();
  return (
    <PracticeCall
      offered={me.call_languages}
      next={
        <button type="button" onClick={next} className={primary}>
          {words.next}
        </button>
      }
      others={
        <MoreWays
          me={me}
          live={(text) => <Link href="/ring?setup=1&way=live" className={secondary}>{text}</Link>}
          both={(text) => (
            <Link href="/ring?setup=1&way=both" className={`${quiet} flex items-center justify-center`}>
              {text}
            </Link>
          )}
        />
      }
    />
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
