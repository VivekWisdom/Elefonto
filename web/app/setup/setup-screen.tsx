"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Chevron } from "@/components/chevron";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { LogoMark } from "@/components/logo/logo-mark";
import { Wordmark } from "@/components/logo/wordmark";
import { LanguageChoice, useWords } from "@/components/screens";
import { api, useLoad } from "@/lib/api";
import { type Me, STEPS, type Step } from "@/lib/people";
import { back, hint, quiet } from "@/lib/ui";
import { sheet } from "@/components/columns";
import { How } from "./how";
import { Hours, Kept, Ready, Sound } from "./short-steps";
import { Name } from "./name";
import { People } from "./people";
import { Voice } from "./voice";

/** What every step gets. `next` also saves how far they are, so they can come back later. */
export type StepProps = { me: Me; reload: () => void; next: () => void };

const SCREENS: { [step in Step]: (props: StepProps) => React.ReactNode } = {
  how: How,
  kept: Kept,
  name: Name,
  sound: Sound,
  hours: Hours,
  voice: Voice,
  people: People,
  ready: Ready,
};

/** Once finished, opening it again starts from the beginning. */
function startAt(saved: Me["setup_step"]): Step {
  if (saved === "done") return STEPS[0];
  return saved === "practice" ? "ready" : saved;
}

export function SetupScreen() {
  const router = useRouter();
  const t = useWords();
  const { data: me, failed, reload } = useLoad<Me>("/api/me");
  const [moved, setMoved] = useState<Step | null>(null);
  const [error, setError] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  // Start each step at the top, for people who scroll and for screen readers.
  useEffect(() => {
    if (!moved) return;
    window.scrollTo(0, 0);
    top.current?.focus();
  }, [moved]);

  // They went to a call, which says itself that it was made. So it is the server's step that counts
  // when they come back, also with the phone's own button.
  useEffect(() => () => setMoved(null), []);

  if (!me) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;

  const step = moved ?? startAt(me.setup_step);
  const at = STEPS.indexOf(step);
  const last = at === STEPS.length - 1;
  const Screen = SCREENS[step];

  async function save(to: Step | "done", paused = false) {
    setError(false);
    try {
      await api("/api/me/setup", { method: "PUT", json: { step: to, paused } });
      // Finished, so the phone's back button doesn't lead here again.
      if (to === "done") router.replace("/");
      else if (paused) router.push("/");
      else setMoved(to);
    } catch {
      setError(true);
    }
  }

  const next = () => void save(last ? "done" : STEPS[at + 1]);

  const progress = (
    <div className="h-2 rounded-full bg-foreground/10" aria-hidden>
      <div
        className="h-2 rounded-full bg-accent"
        style={{ width: `${((at + 1) / STEPS.length) * 100}%` }}
      />
    </div>
  );

  const later = !last && (
    <button type="button" onClick={() => void save(step, true)} className={quiet}>
      {t.setup.later}
    </button>
  );

  // On a computer: how far they are at the left, always in view, and the step on a sheet beside it.
  return (
    <div className="contents wide:grid wide:flex-1 wide:grid-cols-[clamp(18rem,30vw,28rem)_minmax(0,1fr)]">
      <div className="hidden border-r border-foreground/10 bg-white/60 p-12 wide:sticky wide:top-0 wide:flex wide:h-dvh wide:flex-col wide:justify-between">
        <Wordmark className="h-12 self-start" />
        <LogoMark state="calm" moves={false} className="size-40 self-center rounded-4xl" />
        <div className="flex flex-col gap-3">
          <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-4">
            <p className="text-xl font-semibold">{t.setup.step(at + 1, STEPS.length)}</p>
            {later}
          </div>
          {progress}
        </div>
      </div>
      <div className="contents wide:flex wide:min-w-0 wide:px-12 wide:py-10">
        <div className={`contents ${sheet} wide:m-auto wide:flex wide:w-full wide:max-w-2xl wide:flex-col wide:gap-8 wide:p-10`}>
          {at === 0 && <LanguageChoice />}
          {/* Each step begins here for a keyboard and a screen reader, also where it isn't drawn. */}
          <div ref={top} tabIndex={-1} className="flex flex-col gap-3 outline-none wide:sr-only">
            <div className="flex flex-wrap items-center justify-between gap-x-4">
              <p className={hint}>{t.setup.step(at + 1, STEPS.length)}</p>
              <span className="wide:hidden">{later}</span>
            </div>
            {progress}
          </div>

          <Screen key={step} me={me} reload={reload} next={next} />

          {error && (
            <p role="alert" className="text-xl text-danger">
              {t.didntSave}
            </p>
          )}
          <div className="flex flex-wrap justify-between gap-x-4">
            {at > 0 && !last ? (
              <button type="button" onClick={() => void save(STEPS[at - 1])} className={back}>
                <Chevron back />
                {t.back}
              </button>
            ) : (
              <span />
            )}
            {/* There it would do the same as Next. */}
            {!last && step !== "kept" && (
              <button type="button" onClick={next} className={quiet}>
                {t.setup.skip}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
