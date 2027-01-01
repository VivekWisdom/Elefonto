import type { Metadata } from "next";
import Link from "next/link";
import { Back } from "@/components/back";
import { Home } from "@/components/home";
import { Footer } from "@/components/footer";
import { en } from "@/lib/words/en";
import app from "../../../app.config.json";

export const metadata: Metadata = {
  title: "Terms of use",
  description: `What you agree to when you use ${app.name}, and what it can’t promise.`,
  alternates: { canonical: "/terms" },
};

// As on the privacy page: check the code before changing a line that says what the app does.

const YOU: string[] = [
  "Be 18 or over.",
  "Ask each person before you add them. Tell them that an AI speaks first, and note a yes only if they gave it. For someone under 18, a parent or guardian has to say yes too.",
  "Respect a no. If someone says “stop calling me”, the app won’t call them again. Don’t get around that by adding them a second time.",
  "Copy only your own voice. Never play or imitate someone else’s.",
  "If you keep the words of your chats, or someone writes to you, they are for you. Share what someone said only if they agree.",
  "Photograph only letters that you may share, and nothing medical or from a bank.",
  "Use it for your own family and friends. Not for selling, campaigns, collecting money, checking on someone in secret, scaring anyone or pretending to be someone else.",
  "Don’t try to get around the daily limits, or to break or overload the app.",
];

const AI: string[] = [
  "It always says that it’s an AI, also when it opens a call in a copy of your voice.",
  "It can be wrong. It may mishear, mix up names, translate badly or leave something out of a recap. If something matters, ask the person yourself.",
  "It gives no medical, legal or money advice. Don’t decide such things from what it says or notes.",
];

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

function List({ lines }: { lines: string[] }) {
  return (
    <ul className="flex list-disc flex-col gap-3 pl-6">
      {lines.map((text) => (
        <li key={text}>{text}</li>
      ))}
    </ul>
  );
}

export default function TermsPage() {
  return (
    <>
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-16 px-6 py-10 text-xl md:py-16">
      <header className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Home />
          <Back to="/">{app.name}</Back>
        </div>
        <h1 className="text-5xl leading-none font-semibold tracking-tight md:text-7xl">
          Terms of use
        </h1>
        <p className="text-2xl">
          {app.name} helps you call your family. When you use it, you agree to what is on this page.
          What is kept about you, and how to delete it, is on the{" "}
          <Link href="/privacy" className={link}>
            privacy page
          </Link>
          .
        </p>
        <p className="text-muted">Last changed on 1 January 2027.</p>
      </header>

      <Section title="It isn’t an emergency service">
        <p>
          If someone is in danger, call 112 or your local emergency number. The app tries to notice
          when somebody needs help, and to alert you. It can miss it, and an alert can come late or
          not at all: when notifications are off, a phone has no internet or a service is down. Never
          let it be the only way you look after someone.
        </p>
        <p>
          Two people with accounts can write to each other only where the app lets them and both said
          yes to it. Nobody and no AI checks what they write. A call
          for help in such a text alerts no one but the person who reads it. If a text harasses,
          threatens or deceives you, you can report it to us below the text. We read it only if you
          send it along.
        </p>
      </Section>

      <Section title="What we ask of you">
        <List lines={YOU} />
      </Section>

      <Section title={`What to know about ${app.name} AI`}>
        <List lines={AI} />
      </Section>

      <Section title="If you get a call">
        <p>
          You don’t have to talk to {app.name} AI, and you can hang up at any time. Say “stop calling me” and
          the person who added you can’t call you from here any more. If you say it to the AI on a
          phone number, our calls to you pause until that person has asked you if you meant it. If the
          voice was copied without permission, open the call’s link again within a week and press
          “Report a copied voice”. The copy is deleted at once.
        </p>
        <p>
          If you both have an account, either of you can end the connection on the other’s page. Then
          no more calls or texts come from them. What was written before stays with each of you until
          you delete it.
        </p>
      </Section>

      <Section title="What we can’t promise">
        <p>
          The app is free, new and made by a very small team. Calls are limited each day. A call may
          not connect, and the app may change, pause or end. It depends on other companies, which are
          named on the privacy page.
        </p>
        <p>
          We offer it as it is, and as far as the law allows we aren’t liable for loss that comes from
          using it or from not being able to. Nothing here takes away rights that the law gives you.
        </p>
      </Section>

      <Section title="When it ends">
        <p>
          You can stop at any time and delete everything in{" "}
          <Link href="/settings" className={link}>
            Settings
          </Link>
          . Without signing in, your space is deleted after three days anyway. We may deactivate an
          account that is used to harm, scare or deceive someone. It can then reach nobody, and
          the app shows its owner only that, with the way to write to us and to delete everything. Nothing
          is deleted by that, and whoever wants what we keep about them can write to us. After three calls in which the voice was reported,
          an account can’t copy a voice any more.
        </p>
      </Section>

      <Section title="If this page changes">
        <p>
          The date at the top says when it last changed. If you go on using the app after that, the
          new version counts. If you don’t agree with it, delete your space.
        </p>
      </Section>

      <Section title="Questions">
        <p>
          Write to{" "}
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
