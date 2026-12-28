"use client";

import { useMayHaveWords } from "@/components/keep-words";
import { LogoMark } from "@/components/logo/logo-mark";
import { useMe, useWords } from "@/components/screens";
import { chip, hint } from "@/lib/ui";

const button = "rounded-full px-5 py-2 text-center text-lg font-semibold";
const main = `${button} bg-accent text-white`;
const other = `${button} border-2 border-foreground/20`;

export type Of = "add" | "call" | "tell" | "busy" | "family" | "remind" | "secret" | "help" | "voice";

/**
 * A small screen of the app, drawn with the app's own words, so that it is in every language and
 * changes with them. Only a picture: the text beside it says the same.
 */
export function Picture({ of, them }: { of: Of; them: string }) {
  return (
    <div aria-hidden inert className="rounded-[2rem] bg-foreground/10 p-2 wrap-anywhere select-none">
      <div className="flex flex-col gap-3 rounded-3xl bg-background p-4">
        <Inside of={of} them={them} />
      </div>
    </div>
  );
}

function Inside({ of, them }: { of: Of; them: string }) {
  const t = useWords();
  const canKeep = useMayHaveWords(useMe());
  switch (of) {
    case "add":
      return (
        <>
          <p className="text-2xl font-semibold">{t.contactFile.invite(them)}</p>
          <p className={main}>{t.account.inviteShort}</p>
        </>
      );
    case "call":
      return (
        <>
          <p className="text-2xl font-semibold">{t.ring.free(them)}</p>
          <p className={main}>{t.ring.join}</p>
        </>
      );
    case "tell":
      return (
        <p className={`${other} flex items-center gap-3 self-start py-1! pl-1.5!`}>
          <LogoMark state="calm" moves={false} className="size-10 shrink-0 rounded-full" />
          {t.tell.open}
        </p>
      );
    case "busy":
      return (
        <>
          <p className={hint}>{t.recap.mood}</p>
          <p className="-mt-3 text-2xl font-semibold">{t.moods.bright}</p>
          <p className={hint}>{t.recap.shared}</p>
          <Line width="w-11/12" />
          <Line width="w-2/3" />
          <p className={hint}>{t.recap.nextTime}</p>
          <Line width="w-4/5" />
        </>
      );
    case "family":
      return (
        <>
          <p className="text-lg">{t.familyCall.nobodyRung}</p>
          <p className={main}>{t.familyCall.make}</p>
        </>
      );
    case "remind":
      return (
        <>
          <p className={`${other} flex items-center justify-center gap-2`}>
            <svg viewBox="0 0 24 24" className="size-6 shrink-0 fill-none stroke-current stroke-2">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path strokeLinecap="round" d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
            {t.calendar.say}
          </p>
          <p className={hint}>{t.calendar.example}</p>
        </>
      );
    case "secret":
      return (
        <>
          <p className="text-xl font-semibold">{t.setupKept.notKept}</p>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-lg">
            <li>{canKeep ? t.kept.recordings : t.setupKept.recordings}</li>
            <li>{t.setupKept.secrets}</li>
          </ul>
        </>
      );
    case "help":
      return (
        <>
          <p className="text-lg">{t.help.open}</p>
          <p className={`${button} bg-danger text-white`}>{t.help.join}</p>
        </>
      );
    case "voice":
      return (
        <>
          <p className="flex flex-wrap gap-2">
            {(["warm", "neutral", "happy"] as const).map((style) => (
              <span key={style} className={chip}>
                {t.styles[style]}
              </span>
            ))}
          </p>
          <p className={other}>{t.hearIt}</p>
          <p className="text-center text-lg text-muted underline underline-offset-4">{t.voice.remove}</p>
        </>
      );
  }
}

/** Where the app has its notes. An invented one would need ten translations. */
function Line({ width }: { width: string }) {
  return <span className={`h-3 rounded-full bg-foreground/15 ${width}`} />;
}
