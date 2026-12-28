"use client";

import Link from "next/link";
import { Back } from "@/components/back";
import { Fold } from "@/components/fold";
import { Footer } from "@/components/footer";
import { IncomingCall } from "@/components/incoming-call";
import { Wordmark } from "@/components/logo/wordmark";
import { LanguageChoice, useAsked, useMe, useWords } from "@/components/screens";
import { TourLink } from "@/components/tour-offer";
import { TryIt } from "@/components/try-it";
import { TryLink, TryMammi } from "@/components/try-link";
import { CALL_LANGUAGE } from "@/lib/call-languages";
import { heading, hint, primary, secondary, title } from "@/lib/ui";
import { Picture } from "./pictures";

/**
 * One line for each question. Its texts are the app's promises too: check the code before changing
 * one. The buttons need a space, so without one there is only the way to get it.
 */
export function GuideScreen() {
  const words = useWords();
  const t = words.guide;
  const me = useMe();
  const asked = useAsked();
  const them = CALL_LANGUAGE[words.language].them;

  return (
    <>
      {me && <IncomingCall />}
      {me && <Back to="/settings">{words.nav.settings}</Back>}
      <Link
        href={me ? "/" : "/welcome"}
        className="self-center rounded-lg focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
      >
        <Wordmark className="h-12" />
      </Link>
      <header className="flex flex-col gap-1">
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.about}</p>
      </header>
      <TourLink from="guide">{words.tour.title}</TourLink>
      {/* Not before we know where to save it: the account's own language would undo the choice. */}
      <div className="min-h-24">{asked && <LanguageChoice withoutSpace={!me} />}</div>

      <div>
        <Fold title={t.add} open>
          <Picture of="add" them={them} />
          <p className="text-xl">{t.addText}</p>
          {me && <Open to="/people/new">{words.addSomeone}</Open>}
        </Fold>
        <Fold title={t.call}>
          <Picture of="call" them={them} />
          <p className="text-xl">{t.callText}</p>
          <p className="text-xl">{words.how.talkText}</p>
          {me && <Open to="/ring">{words.practiceCall}</Open>}
          {!me && asked && <TryLink />}
        </Fold>
        {me?.can_chat && (
          <Fold title={t.write}>
            <p className="text-xl">{t.writeText}</p>
            {me && <Open to="/people">{words.nav.people}</Open>}
          </Fold>
        )}
        {me?.tell_stays && (
          <Fold title={words.tell.open}>
            <Picture of="tell" them={them} />
            <p className="text-xl">{words.tell.you}</p>
            <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
              <li>{words.tell.sayRemind}</li>
              <li>{words.tell.sayLast}</li>
              <li>{words.tell.saySuggest}</li>
            </ul>
          </Fold>
        )}
        <Fold title={t.busy}>
          <Picture of="busy" them={them} />
          <p className="text-xl">{t.busyText}</p>
          {me && <Open to="/people">{words.nav.people}</Open>}
        </Fold>
        {me?.can_family_call && (
          <Fold title={t.family}>
            <Picture of="family" them={them} />
            <p className="text-xl">{t.familyText}</p>
            {me && <Open to="/people/family">{words.familyCall.title}</Open>}
          </Fold>
        )}
        <Fold title={t.remind}>
          <Picture of="remind" them={them} />
          <p className="text-xl">{me?.tell_speaks ? <>{t.remindSpoken}</> : <>{t.remindText}</>}</p>
          {me && <Open to="/calendar">{words.nav.calendar}</Open>}
        </Fold>
        <Fold title={t.secret}>
          <Picture of="secret" them={them} />
          <p className="text-xl">{t.secretText}</p>
        </Fold>
        <Fold title={t.help}>
          <Picture of="help" them={them} />
          <p className="text-xl">{t.helpText}</p>
          <p className="text-xl font-semibold">{words.help.limits}</p>
          {me && <Open to="/settings">{words.nav.settings}</Open>}
        </Fold>
        <Fold title={t.voice}>
          <Picture of="voice" them={them} />
          <p className="text-xl">{t.voiceText}</p>
          {me?.can_send_messages && <p className="text-xl">{words.family.voiceAbout}</p>}
          {me && <Open to="/voice">{words.voice.title}</Open>}
        </Fold>
      </div>

      {/* Never folded. */}
      <section className="flex flex-col gap-3">
        <h2 className={heading}>{t.limits}</h2>
        <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
          <li>{t.limitLink}</li>
          <li>{t.limitWrong}</li>
          <li>{t.limitPhone}</li>
        </ul>
      </section>

      {me ? (
        <Link href="/" className={primary}>
          {words.ring.backToToday}
        </Link>
      ) : (
        asked && (
          <div className="flex flex-col gap-3">
            <TryMammi />
            <p className={hint}>{words.welcome.kept}</p>
            <TryIt to="/" />
          </div>
        )
      )}
      {!me && <Footer words={words} />}
    </>
  );
}

function Open({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <Link href={to} className={secondary}>
      {children}
    </Link>
  );
}
