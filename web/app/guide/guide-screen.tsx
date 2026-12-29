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
import { type Of, Picture } from "./pictures";

/** On a computer the questions are on the left, and these beside them. On a phone no such box is there. */
const beside = "contents lg:col-start-2 lg:flex lg:flex-col lg:gap-6";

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
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 px-6 py-8 lg:grid lg:max-w-7xl lg:flex-none lg:grid-cols-[minmax(0,1fr)_20rem] lg:grid-rows-[auto_auto_1fr] lg:items-start lg:gap-x-12 lg:px-12 lg:pb-16">
        <div className="contents lg:col-span-2 lg:flex lg:flex-col lg:gap-6">
          {me && <Back to="/settings">{words.nav.settings}</Back>}
          <Link
            href={me ? "/" : "/welcome"}
            className="self-center rounded-lg lg:self-start focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
          >
            <Wordmark className="h-12" />
          </Link>
          <header className="flex flex-col gap-1">
            <h1 className={title}>{t.title}</h1>
            <p className="text-xl">{t.about}</p>
          </header>
        </div>

        <div className={`${beside} lg:row-start-2`}>
          <TourLink from="guide">{words.tour.title}</TourLink>
          {/* Not before we know where to save it: the account's own language would undo the choice. */}
          <div className="min-h-24">{asked && <LanguageChoice withoutSpace={!me} />}</div>
        </div>

        <div className="lg:col-start-1 lg:row-span-2 lg:row-start-2 lg:overflow-hidden lg:rounded-3xl lg:bg-white lg:px-8 lg:shadow-sm lg:shadow-foreground/10 lg:*:first:-mt-px">
          <Fold title={t.add} open>
            <Pictured of="add" them={them}>
              <p className="text-xl">{t.addText}</p>
              {me && <Open to="/people/new">{words.addSomeone}</Open>}
            </Pictured>
          </Fold>
          <Fold title={t.call}>
            <Pictured of="call" them={them}>
              <p className="text-xl">{t.callText}</p>
              <p className="text-xl">{words.how.talkText}</p>
              {me && <Open to="/ring">{words.practiceCall}</Open>}
              {!me && asked && <TryLink />}
            </Pictured>
          </Fold>
          {me?.can_chat && (
            <Fold title={t.write}>
              <p className="text-xl">{t.writeText}</p>
              {me && <Open to="/people">{words.nav.people}</Open>}
            </Fold>
          )}
          {me?.tell_stays && (
            <Fold title={words.tell.open}>
              <Pictured of="tell" them={them}>
                <p className="text-xl">{words.tell.you}</p>
                <ul className="flex list-disc flex-col gap-2 pl-6 text-xl">
                  <li>{words.tell.sayRemind}</li>
                  <li>{words.tell.sayLast}</li>
                  <li>{words.tell.saySuggest}</li>
                </ul>
              </Pictured>
            </Fold>
          )}
          <Fold title={t.busy}>
            <Pictured of="busy" them={them}>
              <p className="text-xl">{t.busyText}</p>
              {me && <Open to="/people">{words.nav.people}</Open>}
            </Pictured>
          </Fold>
          {me?.can_family_call && (
            <Fold title={t.family}>
              <Pictured of="family" them={them}>
                <p className="text-xl">{t.familyText}</p>
                {me && <Open to="/people/family">{words.familyCall.title}</Open>}
              </Pictured>
            </Fold>
          )}
          <Fold title={t.remind}>
            <Pictured of="remind" them={them}>
              <p className="text-xl">{me?.tell_speaks ? <>{t.remindSpoken}</> : <>{t.remindText}</>}</p>
              {me && <Open to="/calendar">{words.nav.calendar}</Open>}
            </Pictured>
          </Fold>
          <Fold title={t.secret}>
            <Pictured of="secret" them={them}>
              <p className="text-xl">{t.secretText}</p>
            </Pictured>
          </Fold>
          <Fold title={t.help}>
            <Pictured of="help" them={them}>
              <p className="text-xl">{t.helpText}</p>
              <p className="text-xl font-semibold">{words.help.limits}</p>
              {me && <Open to="/settings">{words.nav.settings}</Open>}
            </Pictured>
          </Fold>
          <Fold title={t.voice}>
            <Pictured of="voice" them={them}>
              <p className="text-xl">{t.voiceText}</p>
              {me?.can_send_messages && <p className="text-xl">{words.family.voiceAbout}</p>}
              {me && <Open to="/voice">{words.voice.title}</Open>}
            </Pictured>
          </Fold>
        </div>

        <div className={`${beside} lg:row-start-3`}>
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
        </div>
      </main>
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

/** The picture, and what it shows below it. Beside it once there is room for both. */
function Pictured({ of, them, children }: { of: Of; them: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-4 lg:max-w-xl xl:grid xl:max-w-none xl:grid-cols-[18rem_minmax(0,1fr)] xl:items-start xl:gap-8">
      <Picture of={of} them={them} />
      <div className="flex flex-col gap-4">{children}</div>
    </div>
  );
}
