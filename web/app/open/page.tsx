import type { Metadata } from "next";
import Link from "next/link";
import { Back } from "@/components/back";
import { Home } from "@/components/home";
import { Footer } from "@/components/footer";
import { en } from "@/lib/words/en";
import app from "../../../app.config.json";
import { CHECKS, LIMITS, RULES } from "./lists";

export const metadata: Metadata = {
  title: "Open source",
  description: `The code of ${app.name}, every promise it makes, what doesn’t work yet and how it was tested.`,
  alternates: { canonical: "/open" },
};

const link =
  "font-semibold underline underline-offset-4 focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-5">
      <h2 className="text-3xl font-semibold tracking-tight md:text-4xl">{title}</h2>
      {children}
    </section>
  );
}

function List({ of }: { of: string[] }) {
  return (
    <ul className="flex list-disc flex-col gap-3 pl-6">
      {of.map((one) => (
        <li key={one}>{one}</li>
      ))}
    </ul>
  );
}

export default function OpenPage() {
  return (
    <>
      <main className="mx-auto flex w-full max-w-3xl flex-col gap-16 px-6 py-10 text-xl md:py-16">
        <header className="flex flex-col gap-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <Home />
            <Back to="/">{app.name}</Back>
          </div>
          <h1 className="text-5xl leading-none font-semibold tracking-tight md:text-7xl">
            Open source
          </h1>
          <p className="text-2xl">
            Anyone can read how {app.name} works, and check that it does what it promises.
          </p>
        </header>

        <Section title="The code">
          <ul className="flex flex-col gap-3">
            <li>
              <a href={app.code} className={link}>
                All of it on GitHub
              </a>
              , under the MIT licence. The name, the logo and the elephant aren’t part of that.
            </li>
            <li>
              <a href={`${app.code}/blob/main/docs/plan.md`} className={link}>
                The plan
              </a>{" "}
              says how it is designed.
            </li>
            <li>
              <a href={`${app.code}/blob/main/PROGRESS.md`} className={link}>
                The progress notes
              </a>{" "}
              say what was built when, and how it was tested.
            </li>
          </ul>
        </Section>

        <Section title="Every promise">
          <p>These are rules in the code, and each has automated tests.</p>
          <List of={RULES} />
        </Section>

        <Section title="What doesn’t work yet">
          <List of={LIMITS} />
        </Section>

        <Section title="How it was tested">
          <p>
            All with made-up conversations and synthetic voices. It was tuned on most of the same
            sets, so expect lower numbers with real speech.
          </p>
          <dl className="flex flex-col divide-y divide-foreground/15">
            {CHECKS.map(([check, result, when]) => (
              <div key={check} className="flex flex-col gap-1 py-4">
                <dt className="font-semibold">{check}</dt>
                <dd>{result}</dd>
                <dd className="text-lg text-muted">{when}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section title="More">
          <p>
            What we keep is on the{" "}
            <Link href="/privacy" className={link}>
              privacy page
            </Link>
            . Something wrong here? Write to{" "}
            <a href={`mailto:${app.contact}`} className={link}>
              {app.contact}
            </a>
            .
          </p>
        </Section>
      </main>
      <Footer words={en} />
    </>
  );
}
