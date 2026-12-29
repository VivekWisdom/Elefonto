"use client";

import Link from "next/link";
import { Fragment, useSyncExternalStore } from "react";
import { Footer } from "@/components/footer";
import { SarvamMark } from "@/components/sarvam-mark";
import { OpeningWordmark } from "@/components/logo/opening-wordmark";
import { GoogleSignIn } from "@/components/keep-space";
import { useWords } from "@/components/screens";
import { TryIt } from "@/components/try-it";
import { TryMammi } from "@/components/try-link";
import { goodbye } from "@/lib/farewell";
import { primary, secondary } from "@/lib/ui";
import { Answers } from "./answers";
import { Hello } from "./hello";
import { HowItWorks } from "./how";
import { InLanguage, usePage } from "./in-language";
import { Joys } from "./joys";
import { Menu } from "./menu";
import { Offer } from "./offer";
import { Promises } from "./promises";
import { Story } from "./story";
import { Held } from "./string-phone";
import { Watch } from "./watch";
import { TOOLS } from "./words";

const wide = "mx-auto w-full max-w-6xl px-6 md:px-12";
const tan = "text-[#e0ab74]"; // the same cup on green, where the brown would sink in

const tile = "flex flex-col gap-1 rounded-2xl p-4 md:p-5";

/** Turn it off when a screen or a rule in the film changes, until it is made again. */
const SHOW_FILM = true;

/** In some languages it is a question and an answer. A line then ends after the question, if at all. */
function Tagline() {
  const { t } = usePage();
  return t.tagline.split(/(?<=\?) /).map((part, at) => (
    <Fragment key={at}>
      {at > 0 && " "}
      <span className="inline-block">{part}</span>
    </Fragment>
  ));
}

/** The white card that the elephant goes down behind, at the top of the page and at its end. */
function Start({ inside, line, note }: { inside?: boolean; line?: string; note: string }) {
  const { ring } = useWords();
  return (
    <div
      className={`on-paper relative mx-auto flex w-full flex-col gap-2 rounded-3xl px-4 py-2.5 text-center md:gap-3 md:p-5 ${inside ? "max-w-md" : "max-w-3xl [&:is(:lang(ta),:lang(ml))]:max-w-4xl"}`}
    >
      {line && <p className="text-lg leading-snug font-semibold text-balance md:text-xl">{line}</p>}
      {inside ? (
        <Link href="/" className={`${primary} tug`}>
          {ring.backToToday}
        </Link>
      ) : (
        <>
          {/* The recorded call comes first: it needs no space, and shows what the app is for. */}
          <TryMammi className="tug max-md:px-4 max-md:py-1.5 max-md:text-xl" />
          {/* Above the other two, which open a space, so that it is seen before they can be pressed. */}
          <p className="text-base leading-snug text-muted text-balance">{note}</p>
          <div className="grid items-start gap-2 max-md:[&_button]:text-lg md:gap-3 [&_button]:min-h-12 [&_button]:py-1 lg:grid-cols-2">
            <TryIt to="/" />
            <GoogleSignIn className={`${secondary} min-h-12! py-1! px-3! text-lg max-md:text-base! max-md:[&:is(:lang(ta),:lang(ml),:lang(kn))]:text-[0.9rem]!`} />
          </div>
        </>
      )}
    </div>
  );
}

const never = () => () => {};

/** Once, to someone who just deleted everything. */
function Farewell() {
  const sentence = useSyncExternalStore(never, goodbye, () => null);
  if (!sentence) return null;
  return (
    <p role="status" className="bg-foreground px-4 py-3 text-center text-lg font-semibold text-background">
      {sentence}
    </p>
  );
}

/** For someone with no space yet. `inside` is for someone who has one. */
export function Landing({ inside }: { inside?: boolean }) {
  return (
    <InLanguage inside={inside}>
      <Page inside={inside} />
    </InLanguage>
  );
}

function Page({ inside }: { inside?: boolean }) {
  const { t } = usePage();
  const words = useWords();
  const { sarvam, places } = t;
  return (
    <>
    <main className="overflow-x-clip">
      {/* Fills the window. The drawing takes the height that the rest leaves, so the buttons stay in view. */}
      <div className="first pull">
        {!inside && <Farewell />}
        <header className="mx-auto flex w-full max-w-[95rem] flex-wrap items-center justify-between gap-2 px-3 py-3 md:px-10">
          <OpeningWordmark className="h-8 shrink-0 max-[340px]:h-6 md:h-[clamp(2.75rem,8svh,4rem)]" />
          <Menu inside={inside} />
        </header>
        {!inside && <Offer />}
        <div className="on-green flex flex-1 flex-col px-3 pt-2 pb-2 md:px-10 md:pt-6 md:pb-6">
          <div className="first-drawing mx-auto w-full max-w-[90rem]">
            <Hello size="first-held" you="text-foreground" them={tan}>
              <h1 tabIndex={-1} className="first-title font-semibold tracking-tight focus:outline-none">
                <span>
                  <Tagline />
                </span>
              </h1>
            </Hello>
          </div>
          <Start inside={inside} line={t.top.line} note={words.welcome.kept} />
        </div>
        <SarvamMark className="justify-center">Powered by</SarvamMark>
      </div>

      <Story />

      <Answers />

      <HowItWorks />

      {SHOW_FILM && (
        <section className={`${wide} flex flex-col gap-6 pt-16 md:gap-8 md:pt-24`}>
          <h2 className="text-4xl leading-tight font-semibold tracking-tight text-balance md:text-5xl">
            {t.film.title}
          </h2>
          <Watch />
          <p className="text-lg text-muted">{t.film.what}</p>
        </section>
      )}

      <Joys />

      <section className="bg-[#f2b134]">
        <div className={`${wide} py-14 md:py-20`}>
          <h2 className="text-4xl leading-tight font-semibold tracking-tight text-balance md:text-5xl">
            {places.title}
          </h2>
          <ul className="mt-8 grid gap-8 md:grid-cols-3">
            {[places.browser, places.android, places.iPhone].map(([where, how]) => (
              <li key={where} className="flex flex-col gap-1 border-t-4 border-foreground pt-4">
                <h3 className="text-3xl font-semibold">{where}</h3>
                <p className="text-xl">{how}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <Promises />

      <section className={`${wide} py-16 md:py-24`}>
        <h2 className="text-4xl leading-tight font-semibold tracking-tight text-balance md:text-5xl [&:is(:lang(ta),:lang(ml))]:max-md:text-3xl">
          {sarvam.title}
        </h2>
        <ul className="mt-8 grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-4 lg:grid-cols-4">
          {TOOLS.map(([name, job]) => (
            <li key={name} className={`${tile} bg-white`}>
              <h3 lang="en" className="text-xl leading-tight font-semibold">
                {name}
              </h3>
              <p className="text-lg leading-snug opacity-80 [&:is(:lang(ta),:lang(ml))]:max-md:text-base">{sarvam[job]}</p>
            </li>
          ))}
          <li className={`${tile} bg-accent text-white`}>
            <h3 className="text-xl leading-tight font-semibold">{sarvam.ourCode[0]}</h3>
            <p className="text-lg leading-snug opacity-80 [&:is(:lang(ta),:lang(ml))]:max-md:text-base">{sarvam.ourCode[1]}</p>
          </li>
        </ul>
      </section>

      <section className="pull on-green pt-14 md:pt-20">
        <div className="tighten mx-auto max-w-7xl px-3 md:px-10">
          <Held
            size="[--cup:3.25rem] [--hang:11rem] [--elephant:7rem] md:[--cup:7rem] md:[--hang:13rem] md:[--elephant:8.5rem]"
            you="text-foreground"
            them={tan}
          >
            <h2 className="absolute inset-x-0 top-16 text-center text-[calc(var(--fit,1)*min(3.1rem,13vw))] leading-none [&:not(:lang(en))]:leading-[1.15] font-semibold tracking-tight text-balance md:top-24 md:text-[calc(var(--fit,1)*5.5rem)]">
              <Tagline />
            </h2>
          </Held>
        </div>
        {/* As the string tightens, he goes down behind it. */}
        <div className="relative -mt-14 px-3 pb-14 md:-mt-24 md:pb-20">
          <Start inside={inside} note={t.end.careful} />
        </div>
      </section>
    </main>
    <Footer words={words} />
    </>
  );
}
