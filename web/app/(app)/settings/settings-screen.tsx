"use client";

import Link from "next/link";
import { About } from "@/components/about";
import { Chevron } from "@/components/chevron";
import { boxed, Column, Columns, sheet } from "@/components/columns";
import { DeleteEverything } from "@/components/delete-everything";
import { Fold } from "@/components/fold";
import { KeepSpace } from "@/components/keep-space";
import { AboutMe, KeepWords } from "@/components/keep-words";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { NotificationSettings } from "@/components/notifications";
import { OwnHoursSettings } from "@/components/own-hours";
import { MissedNumber } from "@/components/missed-calls";
import { OwnNumber } from "@/components/own-number";
import { PhoneLine } from "@/components/phone-line";
import { PhoneMinutes } from "@/components/phone-minutes";
import { LanguageChoice, useWords } from "@/components/screens";
import { ShareApp } from "@/components/share-app";
import { SpokenAnswers } from "@/components/spoken-answers";
import { TourLink } from "@/components/tour-offer";
import { useLoad } from "@/lib/api";
import type { Me } from "@/lib/people";
import { heading, hint, quiet, secondary, title } from "@/lib/ui";
import { adminLink } from "../admin/link";

/**
 * The language of the screens, notifications and the account. The language of someone's calls is on
 * their own page.
 */
export function SettingsScreen() {
  const words = useWords();
  const t = words.settings;
  const { data: me, failed, reload } = useLoad<Me>("/api/me");

  if (!me) {
    return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  }
  return (
    <Columns className="wide:grid-rows-[auto_auto_1fr] wide:gap-y-6">
      <h1 className={`${title} wide:col-span-2`}>{words.nav.settings}</h1>
      {/* First on a phone. On a wide screen it is at the top of the narrow column. */}
      <Column className={`${sheet} wide:col-start-2`}>
        <section data-tour="language" className="flex flex-col gap-3">
          <LanguageChoice />
          <p className={hint}>{t.appHint}</p>
        </section>

        {me.notify_key && <NotificationSettings publicKey={me.notify_key} />}
      </Column>

      <Column className="wide:col-start-1 wide:row-span-2 wide:row-start-2">
        <Page href="/voice" name={words.voice.title} />
        {me.sees_guard && <Page href="/guard" name={words.guard.title} />}
        {me.can_watch_calls && (
          <Page href="/long-calls" name={words.longCalls.title} about={words.longCalls.about} />
        )}
        {me.sees_numbers && <Page href="/admin" name={adminLink.name} about={adminLink.about} />}

        <div className={`contents wide:flex wide:flex-col wide:gap-8 ${sheet}`}>
          <div data-tour="hours">
            <OwnHoursSettings />
          </div>

          {me.tell_speaks && <SpokenAnswers />}

          {me.can_keep_words && <KeepWords paused={me.paused?.includes("words")} />}
          {me.can_keep_words && <AboutMe />}

          <PhoneLine />
          {me.takes_missed_calls && <MissedNumber />}
          {me.phone_money && <PhoneMinutes />}
          {(me.calls_phones || me.brings_in) && <OwnNumber />}
        </div>
      </Column>

      <Column className="wide:col-start-2">
        <div className={`contents wide:block wide:empty:hidden ${sheet}`}>
          <KeepSpace me={me} />
        </div>

        <ShareApp />

        <Fold title={words.declutter.help}>
          <TourLink from="settings">{words.tour.title}</TourLink>
          <Link href="/guide" className={secondary}>
            {words.guide.title}
          </Link>
          <Link href="/setup" className={secondary}>
            {t.setupAgain}
          </Link>
          <p className="flex flex-wrap justify-center gap-x-8">
            <Link href="/how-it-works" className={`${quiet} flex items-center`}>
              {words.voice.howItWorks}
            </Link>
            <Link href="/privacy" className={`${quiet} flex items-center`}>
              {words.voice.privacy}
            </Link>
            <Link href="/terms" className={`${quiet} flex items-center`}>
              {words.voice.terms}
            </Link>
          </p>
        </Fold>

        <About />

        <DeleteEverything />
      </Column>
    </Columns>
  );
}

/** A page inside Settings. */
function Page({ href, name, about }: { href: string; name: string; about?: string }) {
  return (
    <Link
      href={href}
      className={`flex items-center gap-4 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed} focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground`}
    >
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className={heading}>{name}</span>
        {about && <span className={hint}>{about}</span>}
      </span>
      <Chevron />
    </Link>
  );
}
