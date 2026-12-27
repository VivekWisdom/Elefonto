"use client";

import Image from "next/image";
import Link from "next/link";
import { Fragment } from "react";
import { OpeningWordmark } from "@/components/logo/opening-wordmark";
import { GoogleSignIn } from "@/components/keep-space";
import { useWords } from "@/components/screens";
import { TryIt } from "@/components/try-it";
import { hint, primary, quiet } from "@/lib/ui";
import app from "../../../app.config.json";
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

/** In English everywhere, as part of their mark. Sarvam's own file, unchanged, as sarvam.ai/brand-guidelines asks: black on light, linked. */
function PoweredBy() {
  return (
    <a
      href="https://www.sarvam.ai"
      lang="en"
      className="mt-10 flex min-h-12 flex-wrap items-center justify-center gap-x-3 gap-y-1 text-lg text-muted"
    >
      Powered by
      <Image src="/sarvam-wordmark.svg" alt="Sarvam AI" width={202} height={32} unoptimized className="h-4 w-auto" />
    </a>
  );
}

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

function Way({ inside }: { inside?: boolean }) {
  const { ring } = useWords();
  return inside ? (
    <Link href="/" className={`${primary} tug`}>
      {ring.backToToday}
    </Link>
  ) : (
    <div className="flex flex-col gap-4">
      <TryIt to="/" />
      <GoogleSignIn />
    </div>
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
  const { voice } = useWords();
  const { sarvam, places } = t;
  return (
    <main className="overflow-x-clip">
      <header className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-4 pt-3 pb-4 md:px-10 md:pt-4 md:pb-5">
        <OpeningWordmark className="h-8 shrink-0 md:h-16" />
        <Menu inside={inside} />
      </header>
      {!inside && <Offer />}
      <div className="pull">
        <div className="on-green pt-6 md:pt-8">
          <div className="mx-auto max-w-7xl px-3 md:px-10">
            <Hello
              size="[--cup:3.25rem] [--hang:17rem] [--elephant:8.5rem] md:[--cup:7rem] md:[--hang:22.5rem] md:[--elephant:12rem]"
              you="text-foreground"
              them={tan}
            >
              <h1 tabIndex={-1} className="absolute inset-x-0 top-12 mx-auto max-w-[8ch] text-center text-[calc(var(--fit,1)*min(3.4rem,13vw))] leading-[0.98] [&:not(:lang(en))]:leading-[1.15] font-semibold tracking-tight focus:outline-none md:top-20 md:max-w-[10ch] md:text-[calc(var(--fit,1)*4.25rem)] lg:text-[calc(var(--fit,1)*7.25rem)] [&:not(:lang(en))]:max-w-[13.5rem] md:[&:not(:lang(en))]:max-w-[26rem] lg:[&:not(:lang(en))]:max-w-[44rem]">
                <Tagline />
              </h1>
            </Hello>
          </div>
        </div>
        <section className="mx-auto flex max-w-3xl flex-col items-center px-6 pt-8 pb-16 text-center md:pt-10 md:pb-24">
          <p className="text-xl text-balance md:text-2xl">{t.top.what}</p>
          <div className="mt-7 flex w-full max-w-md flex-col gap-4">
            <Way inside={inside} />
            {!inside && <p className={hint}>{t.top.space}</p>}
          </div>
          <PoweredBy />
        </section>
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

      <section className="on-green pt-14 md:pt-20">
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
      </section>
      <section className="mx-auto flex w-full max-w-md flex-col gap-4 px-6 py-12 text-center md:py-16">
        <Way inside={inside} />
        {!inside && <p className={hint}>{t.end.careful}</p>}
      </section>

      <footer className={`${wide} flex flex-wrap items-center justify-between gap-x-8 border-t border-foreground/15 py-6`}>
        <p lang="en" className={hint}>
          Sarvam Year-End Hackathon
        </p>
        <span className="flex flex-wrap gap-x-8">
          <a href={`mailto:${app.contact}`} className={`${quiet} flex items-center`}>
            {app.contact}
          </a>
          <Link href="/terms" className={`${quiet} flex items-center`}>
            {voice.terms}
          </Link>
          <Link href="/privacy" className={`${quiet} flex items-center`}>
            {voice.privacy}
          </Link>
        </span>
        {t.end.isNew && <p className={`${hint} w-full`}>{t.end.isNew}</p>}
      </footer>
    </main>
  );
}
