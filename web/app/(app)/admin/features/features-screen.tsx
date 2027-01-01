"use client";

import Link from "next/link";
import { notFound } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";
import { Back } from "@/components/back";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { Marked } from "@/components/marked";
import { useLoad } from "@/lib/api";
import { heading, hint, secondary, title } from "@/lib/ui";
import app from "../../../../../app.config.json";
import { dayOf, FEATURES, type FeatureName, testing as t } from "../texts";

type Part = keyof typeof t.parts;
type Waits = "setting" | "app" | "outside";
type Check = { do: string; then: string };
/** As `Shown` in `api/test_steps.py`. */
type Feature = {
  id: string;
  part: Part;
  title: string;
  what: string;
  since: string;
  pr: number | null;
  on: boolean;
  waits_for: Waits | null;
  missing: string | null;
  switched_off: FeatureName[];
  bring: string | null;
  careful: string | null;
  start: string | null;
  steps: string[];
  good: string[];
  thorough: Check[];
  left: (Check & { turn: number })[];
};

/** The part of the address for what stands before the features. */
const FIRST = "before";
const PARTS = Object.keys(t.parts) as Part[];
const WAITS: Waits[] = ["setting", "app", "outside"];

/** What is chosen stands after the `#`, so that Back works and a feature has an address. */
function useChosen() {
  return useSyncExternalStore(
    (changed) => {
      window.addEventListener("hashchange", changed);
      return () => window.removeEventListener("hashchange", changed);
    },
    () => window.location.hash.slice(1),
    () => "",
  );
}

/**
 * Every feature, and beside it what it does and how to try it. On a computer it fills the window, and
 * each side scrolls by itself. On a phone the list comes first, and what is chosen takes its place.
 * For anyone but the owner, and on the live site, the API answers as for a wrong address.
 */
export function FeaturesScreen({ version }: { version: string }) {
  const { data, failed, reload } = useLoad<{ features: Feature[] }>("/api/admin/testing");
  const chosen = useChosen();
  if (failed && failed !== true && failed.status === 404) notFound();
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const on = data.features.filter((one) => one.on);
  const off = data.features.filter((one) => !one.on);
  const left = leftOf(data.features);
  const feature = data.features.find(({ id }) => id === chosen);
  const opened = Boolean(feature) || chosen === FIRST;
  return (
    <div
      lang="en"
      className="flex flex-col gap-6 wide:-mb-28 wide:h-[calc(100dvh-5.5rem)] wide:min-h-120 wide:w-[calc(100vw-var(--menu)-4.5rem)] wide:max-w-none!"
    >
      <header className={`flex-col gap-2 wide:flex-row wide:flex-wrap wide:items-center wide:gap-x-5 wide:[&>a]:mb-0 wide:[&>a]:self-center ${opened ? "hidden wide:flex" : "flex"}`}>
        <Back to="/admin">{t.admin}</Back>
        <h1 className={title}>{t.title}</h1>
        <p className={hint}>{t.counts(on.length, off.length)}</p>
      </header>
      <div className="contents wide:grid wide:min-h-0 wide:flex-1 wide:grid-cols-[minmax(17rem,1fr)_minmax(0,2.4fr)] wide:gap-6">
        <nav
          aria-label={t.list}
          className={`${opened ? "hidden wide:flex" : "flex"} flex-col gap-5 wide:overflow-y-auto wide:rounded-3xl wide:bg-white wide:p-3 wide:shadow-sm wide:shadow-foreground/10`}
        >
          <ul>
            <Item id={FIRST} name={t.before} chosen={!feature}>
              {left.length > 0 && <span className="text-muted">{t.leftCount(left.length)}</span>}
            </Item>
          </ul>
          {PARTS.map((part) => (
            <List key={part} name={t.parts[part]} of={data.features.filter((one) => one.part === part)} chosen={feature} />
          ))}
        </nav>
        <article
          // Another one starts at its top.
          key={feature?.id ?? FIRST}
          tabIndex={0}
          aria-label={feature?.title ?? t.before}
          className={`${opened ? "flex" : "hidden wide:flex"} flex-col gap-6 wide:overflow-y-auto wide:rounded-3xl wide:bg-white wide:p-8 wide:pb-28 wide:shadow-sm wide:shadow-foreground/10`}
        >
          {opened && (
            <a href="#" className={`${secondary} wide:hidden`}>
              {t.all}
            </a>
          )}
          {feature ? <One feature={feature} /> : <Before all={data.features} off={off} version={version} opened={opened} />}
        </article>
      </div>
    </div>
  );
}

function List({ name, of, chosen }: { name: string; of: Feature[]; chosen?: Feature }) {
  if (!of.length) return null;
  return (
    <section className="flex flex-col gap-1">
      <h2 className="px-3 text-lg text-muted">{name}</h2>
      <ul className="flex flex-col">
        {of.map((one) => (
          <Item key={one.id} id={one.id} name={one.title} chosen={one === chosen}>
            {!one.on ? t.off : one.switched_off.length > 0 ? t.somethingOff : one.left.length > 0 && <span className="text-muted">{t.leftMark}</span>}
          </Item>
        ))}
      </ul>
    </section>
  );
}

type ItemProps = { id: string; name: string; chosen: boolean; children?: React.ReactNode };

function Item({ id, name, chosen, children }: ItemProps) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (chosen) ref.current?.scrollIntoView({ block: "nearest" });
  }, [chosen]);
  return (
    <li ref={ref} className="scroll-my-3">
      <a
        href={`#${id}`}
        aria-current={chosen || undefined}
        className={`block rounded-2xl px-3 py-2 hover:bg-foreground/5 focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground ${chosen ? "wide:bg-accent/10" : ""}`}
      >
        <span className="block text-lg leading-snug font-semibold">{name}</span>
        {children && <span className="block text-base text-danger">{children}</span>}
      </a>
    </li>
  );
}

/** The heading of what was chosen. It gets the keyboard, and on a phone the page starts there. */
function Name({ here, children }: { here: boolean; children: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!here) return;
    ref.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [here]);
  return (
    <h2 ref={ref} tabIndex={-1} className="text-3xl leading-tight font-semibold text-balance outline-none">
      {children}
    </h2>
  );
}

/** With the words of the screen in bold. */
function Said({ children }: { children: string }) {
  return <Marked text={children}>{(words) => <b className="font-semibold">{words}</b>}</Marked>;
}

function Lines({ name, of, ordered }: { name: string; of: string[]; ordered?: boolean }) {
  const Kind = ordered ? "ol" : "ul";
  return (
    <section className="flex flex-col gap-3">
      <h3 className={heading}>{name}</h3>
      <Kind className={`flex flex-col gap-3 pl-6 text-lg ${ordered ? "list-decimal" : "list-disc"}`}>
        {of.map((text) => (
          <li key={text}>
            <Said>{text}</Said>
          </li>
        ))}
      </Kind>
    </section>
  );
}

/** Each thing to do with what has to happen beside it, or below it on a phone. */
function Checks({ name, about, of, here }: { name: string; about: string; of: (Check & { of?: Feature })[]; here?: boolean }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className={heading}>{name}</h3>
      <p className={hint}>{about}</p>
      <ol className="flex list-decimal flex-col gap-4 pl-6 text-lg">
        {of.map((check) => (
          <li key={check.do} className="border-t border-foreground/10 pt-4">
            {check.of && !here && (
              <a href={`#${check.of.id}`} className="-mx-3 mb-1 block rounded-2xl px-3 py-1 font-semibold hover:bg-foreground/5 focus-visible:outline-4 focus-visible:outline-foreground">
                {check.of.title}
              </a>
            )}
            <div className="flex flex-col gap-1 wide:grid wide:grid-cols-2 wide:gap-10">
              <p>
                <Said>{check.do}</Said>
              </p>
              <p>
                <span className="text-muted">{t.then}</span> <Said>{check.then}</Said>
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** What nobody has tried yet, in one order over all features. What is off can't be tried. */
const leftOf = (features: Feature[]) =>
  features
    .filter(({ on }) => on)
    .flatMap((one) => one.left.map((check) => ({ ...check, of: one })))
    .sort((a, b) => a.turn - b.turn);

function One({ feature }: { feature: Feature }) {
  const { careful, missing, bring, start, pr, on } = feature;
  const left = leftOf([feature]);
  return (
    <>
      <div className="flex flex-col gap-2">
        <Name here>{feature.title}</Name>
        <p className="text-xl">{feature.what}</p>
        <p className={hint}>{t.since(dayOf(feature.since))}</p>
      </div>
      {!on && (
        <p className="border-l-4 border-danger pl-4 text-lg">
          <b className="font-semibold">{t.missing}</b> {missing}
        </p>
      )}
      {feature.switched_off.length > 0 && (
        <p className="border-l-4 border-danger pl-4 text-lg">
          <b className="font-semibold">{t.switchedOff}</b>{" "}
          {feature.switched_off.map((name) => FEATURES[name].name).join(", ")}
        </p>
      )}
      {careful && <p className="text-lg font-semibold text-danger">{careful}</p>}
      {bring && (
        <p className="text-lg">
          <b className="font-semibold">{t.bring}</b> {bring}.
        </p>
      )}
      <div className="flex flex-col gap-6 wide:grid wide:grid-cols-2 wide:gap-10">
        <Lines name={t.steps} of={feature.steps} ordered />
        <Lines name={t.good} of={feature.good} />
      </div>
      {left.length > 0 && <Checks name={t.left} about={t.leftAbout} of={left} here />}
      {feature.thorough.length > 0 && <Checks name={t.thorough} about={t.thoroughAbout} of={feature.thorough} />}
      {((on && start) || pr) && (
        <p className="flex flex-wrap gap-3">
          {on && start && (
            <Link href={start} className={`${secondary} w-auto!`}>
              {t.start}
            </Link>
          )}
          {pr && (
            <a href={`${app.code}/pull/${pr}`} className={`${secondary} w-auto!`}>
              {t.changed}
            </a>
          )}
        </p>
      )}
    </>
  );
}

type BeforeProps = { all: Feature[]; off: Feature[]; version: string; opened: boolean };

function Before({ all, off, version, opened }: BeforeProps) {
  const day = all.map(({ since }) => since).sort().at(-1);
  const left = leftOf(all);
  return (
    <>
      <Name here={opened}>{t.before}</Name>
      {left.length > 0 && <Checks name={t.left} about={t.leftAbout} of={left} />}
      <Lines name={t.rules} of={t.ruleLines} />
      {day && (
        <section className="flex flex-col gap-3">
          <h3 className={heading}>{t.latest(dayOf(day))}</h3>
          <ul className="-mx-3 grid wide:grid-cols-2 wide:gap-x-8">
            {all
              .filter(({ since }) => since === day)
              .map(({ id, title: name }) => (
                <Item key={id} id={id} name={name} chosen={false} />
              ))}
          </ul>
        </section>
      )}
      {off.length > 0 && (
        <section className="flex flex-col gap-5">
          <h3 className={heading}>{t.offWhy}</h3>
          {WAITS.map((kind) => {
            const these = off.filter(({ waits_for }) => waits_for === kind);
            return (
              these.length > 0 && (
                <div key={kind} className="flex flex-col gap-3">
                  <h4 className="text-xl font-semibold">{t.waits[kind]}</h4>
                  <dl className="flex flex-col gap-3 text-lg wide:grid wide:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] wide:gap-x-8">
                    {these.map(({ id, title: name, missing }) => (
                      <div key={id} className="border-t border-foreground/10 pt-3 wide:col-span-2 wide:grid wide:grid-cols-subgrid">
                        <dt className="font-semibold">{name}</dt>
                        <dd className="wrap-anywhere">{missing}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )
            );
          })}
        </section>
      )}
      <p className={hint}>{t.version(version)}</p>
    </>
  );
}
