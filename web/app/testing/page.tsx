import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Back } from "@/components/back";
import { Chevron } from "@/components/chevron";
import { Home } from "@/components/home";
import { Marked } from "@/components/marked";
import app from "../../../app.config.json";
import { FEATURES, type Feature, isOn, isShown, newestFirst } from "./features";

export const metadata: Metadata = {
  title: "How to test",
  robots: { index: false },
};

const link =
  "font-semibold underline underline-offset-4 focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", timeZone: "UTC" });

const BEFORE: string[] = [
  "Use two browsers, or a normal and a private window: one is you, the other is the person you call.",
  "Wear headphones, or the two sides echo.",
  "Use made-up names and stories. What you say to the AI goes to Sarvam, and each call costs a little.",
  "Everything here is apart from the live site: other accounts, other data. So sign in again here.",
  "Never press the button to call 112. It rings the real emergency number.",
];

function Lines({ of, ordered = false }: { of: string[]; ordered?: boolean }) {
  const List = ordered ? "ol" : "ul";
  return (
    <List className={`flex flex-col gap-2 pl-7 ${ordered ? "list-decimal" : "list-disc"}`}>
      {of.map((text) => (
        <li key={text}>
          <Marked text={text}>{(words) => <b className="font-semibold">{words}</b>}</Marked>
        </li>
      ))}
    </List>
  );
}

function One({ feature, on }: { feature: Feature; on: boolean }) {
  return (
    <li>
      <details className="rounded-3xl bg-white px-5 shadow-sm shadow-foreground/10 md:px-8">
        <summary className="flex min-h-16 cursor-pointer list-none items-center gap-3 rounded-3xl py-3 focus-visible:outline-4 focus-visible:outline-foreground [&::-webkit-details-marker]:hidden">
          <h2 className="min-w-0 flex-1 text-xl font-semibold">{feature.title}</h2>
          <span className="text-muted [[open]>summary>&]:rotate-90">
            <Chevron />
          </span>
        </summary>
        {/* The name is in here, because a browser opens what a link leads into. */}
        <div id={feature.id} className="flex scroll-mt-24 flex-col gap-4 pt-1 pb-6">
        {feature.careful && (
          <p className="font-semibold text-danger">{feature.careful}</p>
        )}
        {!on && feature.toSwitchOn && (
          <p>
            <b className="font-semibold">Still missing here:</b> {feature.toSwitchOn}
          </p>
        )}
        {feature.bring && (
          <p>
            <b className="font-semibold">You need:</b> {feature.bring}.
          </p>
        )}
        <h3 className="font-semibold">Do this</h3>
        <Lines of={feature.steps} ordered />
        <h3 className="font-semibold">Then this has to be true</h3>
        <Lines of={feature.good} />
        <p className="flex flex-wrap gap-x-6 gap-y-2 text-lg text-muted">
          {on && feature.start && (
            <a href={feature.start} className={link}>
              Start here
            </a>
          )}
          {feature.pr && (
            <a href={`${app.code}/pull/${feature.pr}`} className={link}>
              What was changed
            </a>
          )}
        </p>
        </div>
      </details>
    </li>
  );
}

function List({ of, on }: { of: Feature[]; on: boolean }) {
  const days = [...new Set(of.map(({ since }) => since))];
  return days.map((since) => (
    <div key={since} className="flex flex-col gap-4">
      <p className="font-semibold text-muted">{day.format(new Date(since))}</p>
      <ul className="flex flex-col gap-3">
        {of
          .filter((feature) => feature.since === since)
          .map((feature) => (
            <One key={feature.id} feature={feature} on={on} />
          ))}
      </ul>
    </div>
  ));
}

/** Only on the test site and on your own computer. The live site answers as for a wrong address. */
export default function TestingPage() {
  if (!isShown(process.env)) notFound();
  const all = newestFirst(FEATURES);
  const on = all.filter((feature) => isOn(feature, process.env));
  const off = all.filter((feature) => !on.includes(feature));
  return (
    <main lang="en" className="mx-auto flex w-full max-w-3xl flex-col gap-12 px-6 py-10 text-xl md:py-16">
      <header className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Home />
          <Back to="/">{app.name}</Back>
        </div>
        <h1 className="text-5xl leading-none font-semibold tracking-tight md:text-7xl">How to test</h1>
        <p className="text-2xl">Each feature on this test site, the newest first. Tap one to see what to do and what has to happen.</p>
      </header>

      <section className="flex flex-col gap-5">
        <h2 className="text-3xl font-semibold tracking-tight">Before you start</h2>
        <Lines of={BEFORE} />
      </section>

      <section className="flex flex-col gap-6">
        <h2 className="text-3xl font-semibold tracking-tight">Ready to try: {on.length}</h2>
        <List of={on} on />
      </section>

      {off.length > 0 && (
        <section className="flex flex-col gap-6">
          <h2 className="text-3xl font-semibold tracking-tight">Switched off here: {off.length}</h2>
          <p>These are built, but something is still missing on this site. Each says what.</p>
          <List of={off} on={false} />
        </section>
      )}

      <p className="text-lg text-muted">
        Website version {process.env.WEB_VERSION}. It updates itself with every push to the branch
        staging. The AI in calls runs apart from it and is updated by hand.
      </p>
    </main>
  );
}
