"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { CalendarScreen } from "@/app/(app)/calendar/calendar-screen";
import { PersonScreen } from "@/app/(app)/people/[id]/person-screen";
import { SettingsScreen } from "@/app/(app)/settings/settings-screen";
import { TodayScreen } from "@/app/(app)/today-screen";
import { page as inPage } from "@/components/columns";
import { LogoMark } from "@/components/logo/logo-mark";
import { Nav } from "@/components/nav";
import { BelongsTo, useAsked, useMe, useWords } from "@/components/screens";
import { TryIt } from "@/components/try-it";
import { TryMammi } from "@/components/try-link";
import { useWide, WidePages } from "@/components/wide";
import { showMadeUp } from "@/lib/made-up";
import { ABOUT, madeUpMe, madeUpSpace } from "@/lib/made-up-people";
import {
  answered,
  dark,
  GROUP,
  insteadOf,
  notThere,
  place,
  rememberStop,
  ROUND,
  type Screen,
  scrollBy,
  sizeFor,
  type Stop,
  type StopId,
  STOPS,
  stopAfter,
  stoppedAt,
  thatFit,
} from "@/lib/tour";
import { primary, quiet, secondary } from "@/lib/ui";
import { useLeave } from "./leave";
import { useRealLife } from "./real-life";

const WAIT_MS = 2000; // for the screen of a stop. After that it is left out
const LOOK_MS = 40;
const SPEAKS_MS = 2500;

/** The address each has in the app, for the menu. */
const PAGE: Record<Screen, string> = {
  today: "/",
  recap: `/people/${ABOUT.recap}`,
  calendar: "/calendar",
  person: `/people/${ABOUT.person}`,
  settings: "/settings",
};

// Tamil and Malayalam have the longest words, and the three buttons stay in one row.
const narrow = "max-[400px]:[&:lang(ta)]:text-base! max-[400px]:[&:lang(ml)]:text-base!";
const small = `min-h-12! w-auto! px-3.5! text-lg! focus-visible:outline-offset-2! ${narrow}`;
const never = () => () => {};

function onResize(changed: () => void) {
  window.addEventListener("resize", changed);
  return () => window.removeEventListener("resize", changed);
}

/** The chat on a person's page scrolls by itself, and a recap may be longer than what it shows. */
const chatOf = (one: Element) => one.closest('[role="log"]');

function toItsTop(one: Element) {
  const chat = chatOf(one);
  if (chat) chat.scrollTop += one.getBoundingClientRect().top - chat.getBoundingClientRect().top - ROUND;
}

function seen(one: Element) {
  const [box, chat] = [one.getBoundingClientRect(), chatOf(one)?.getBoundingClientRect()];
  if (!chat) return box;
  const [top, bottom] = [Math.max(box.top, chat.top), Math.min(box.bottom, chat.bottom)];
  return new DOMRect(box.left, top, box.width, Math.max(0, bottom - top));
}

/** What this browser remembers decides how it begins, so nothing is drawn before React is there. */
export function TourScreen() {
  const here = useSyncExternalStore(never, () => true, () => false);
  const words = useWords();
  // The made-up people speak the language of the screens, so another language starts it afresh.
  return here ? (
    <WidePages>
      <Tour key={words.language} />
    </WidePages>
  ) : null;
}

/** `ask`: go on from where they stopped, or begin again? */
type At = StopId | "ask" | "end";
type Where = ReturnType<typeof place> & { width: number; height: number };

function Tour() {
  const words = useWords();
  const t = words.tour;
  const me = useMe();
  const wide = useWide(); // the menu is at the side, as in the app
  const grown = useSyncExternalStore(onResize, () => sizeFor(window.innerWidth, window.innerHeight), () => 1);
  const size = wide ? grown : 1;
  const router = useRouter();
  const [before] = useState(stoppedAt);
  const [at, setAt] = useState<At>(before ? "ask" : STOPS[0].id);
  const [by, setBy] = useState<1 | -1>(1);
  const [gone, setGone] = useState<StopId[]>([]);
  const [where, setWhere] = useState<Where | null>(null);
  const [steps, setSteps] = useState(0);
  const [speaks, setSpeaks] = useState(false);
  const group = useRef<HTMLDivElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const line = useRef<HTMLParagraphElement>(null);
  // Before any screen below asks for them.
  useState(() => showMadeUp(madeUpSpace(words)));

  const stops = STOPS.filter(({ id }) => !gone.includes(id));
  const stop: Stop | undefined = STOPS.find(({ id }) => id === at);
  const nth = stops.findIndex(({ id }) => id === at);
  const screen = stop?.screen ?? (at === "end" ? "settings" : "today");
  const said = stop ? t[stop.id as StopId] : at === "ask" ? t.goOn : t.done;
  // Next to what he means, or else on one side and then on the other.
  const onRight = where?.side ? where.side === "left" : nth % 2 === 1;

  const go = useCallback((to: StopId | null, way: 1 | -1) => {
    setBy(way);
    setAt(to ?? "end");
    setSteps((now) => now + 1);
    rememberStop(to); // after the last one there is nothing to go on from
  }, []);

  const leave = useLeave(me ? "/" : "/welcome");
  useRealLife(me, useCallback(() => router.replace("/"), [router]));

  useEffect(answered, []); // whoever is here needs no offer on Today any more

  useEffect(() => {
    const press = (event: KeyboardEvent) => event.key === "Escape" && leave();
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, [leave]);

  // Only the tour scrolls, or what is lit would slide away under the dark layer.
  useEffect(() => {
    const { style } = document.documentElement;
    style.overflow = "hidden";
    return () => {
      style.overflow = "";
    };
  }, []);

  /** Lights what the stop means and puts the group beside it. */
  useEffect(() => {
    const things: readonly string[] = stop?.lit ?? [];
    let timer: ReturnType<typeof setTimeout> | undefined;
    const began = performance.now();

    function find(names = things) {
      return names.flatMap((name) => {
        const found = page.current?.querySelector<HTMLElement>(`[data-tour="${name}"]`);
        return found?.offsetHeight ? [found] : [];
      });
    }
    function look() {
      const found = find();
      const late = performance.now() - began > WAIT_MS;
      const id = stop?.id as StopId | undefined;
      // Never point at nothing. What isn't on this screen is left out before the count shows.
      const absent = notThere(screen, (name) => find([name]).length > 0);
      const missing = STOPS.map((one) => one.id).filter(
        (one) => gone.includes(one) || absent?.includes(one) || (one === id && late && !found.length),
      );
      if (!late && (!absent || (found.length < things.length && !missing.includes(id!)))) {
        timer = setTimeout(look, LOOK_MS);
      } else if (missing.length > gone.length || (id && missing.includes(id))) {
        setGone(missing);
        if (id && missing.includes(id)) go(insteadOf(id, by, missing), by);
      } else {
        if (stop?.opens) found.forEach((one) => one instanceof HTMLDetailsElement && (one.open = true));
        window.scrollTo(0, 0);
        settle();
        watch.observe(page.current!);
        watch.observe(group.current!);
        // When it opens, and when the button that was pressed is gone.
        if (!dialog.current?.contains(document.activeElement)) {
          group.current?.querySelector<HTMLElement>("[data-first]")?.focus({ preventScroll: true });
        }
      }
    }
    function settle() {
      if (!group.current || !page.current) return;
      const [width, height] = [document.documentElement.clientWidth, window.innerHeight];
      const menu = page.current.querySelector("nav");
      // The group stands above the tabs, but he may point at something in them.
      const inTabs = find().some((one) => menu?.contains(one));
      const below = wide ? ROUND : inTabs ? 0 : (menu?.offsetHeight ?? 0);
      const view = {
        top: (line.current?.offsetHeight ?? 0) + ROUND,
        bottom: height - below,
        width: wide ? width : undefined,
        size,
      };
      const tall = group.current.offsetHeight;
      find().forEach(toItsTop);
      const boxes = () => find().map(seen);
      const first = thatFit(boxes(), view, tall);
      if (!first.length) {
        const left = wide ? (width - GROUP * size) / 2 : 0;
        const top = Math.max(view.top, (height - tall) / 2);
        return setWhere({ top, left, side: null, lit: [], width, height });
      }
      window.scrollBy(0, scrollBy(first, view, tall));
      setWhere({ ...place(boxes().slice(0, first.length), view, tall), width, height });
    }

    // Fonts and the length of a text change where things are.
    const watch = new ResizeObserver(settle);
    look();
    window.addEventListener("resize", settle);
    return () => {
      clearTimeout(timer);
      watch.disconnect();
      window.removeEventListener("resize", settle);
    };
  }, [stop, screen, by, gone, go, wide, size]);

  useEffect(() => {
    const start = setTimeout(() => setSpeaks(true));
    const end = setTimeout(() => setSpeaks(false), SPEAKS_MS);
    return () => {
      clearTimeout(start);
      clearTimeout(end);
    };
  }, [at]);

  return (
    <>
      {/* The real screens. Nothing in them can be pressed, reached or read out. */}
      <div
        ref={page}
        inert
        data-wide
        className="tour-page flex min-h-dvh flex-col pt-10 select-none wide:flex-row"
      >
        <BelongsTo me={madeUpMe(words)}>
          {/* On long pages there is room below, so that what is meant can go to the top. */}
          <main
            className={`${inPage} flex flex-1 flex-col gap-8 ${ABOUT[screen] ? "pb-[70dvh]" : "pb-10"}`}
          >
            <Shown key={screen} screen={screen} />
          </main>
          <Nav at={PAGE[screen]} />
        </BelongsTo>
      </div>

      <div ref={dialog} role="dialog" aria-modal="true" aria-label={t.title} aria-describedby="tour-says">
        <svg
          aria-hidden
          className="fixed inset-0 z-20 size-full"
          viewBox={where ? `0 0 ${where.width} ${where.height}` : undefined}
        >
          <path
            d={where ? dark(where.width, where.height, where.lit) : "M0 0H9999V9999H0Z"}
            fillRule="evenodd"
            className="fill-foreground/70"
          />
          <g key={at} className="tour-light">
            {where?.lit.map((box) => (
              <rect
                key={box.top}
                x={box.left}
                y={box.top}
                width={box.right - box.left}
                height={box.bottom - box.top}
                rx="20"
                className="fill-none stroke-[#e0ab74] stroke-4"
              />
            ))}
          </g>
        </svg>
        <p
          ref={line}
          className="fixed inset-x-0 top-0 z-20 flex min-h-10 items-center justify-center gap-3 bg-background px-3 text-center text-base leading-tight font-semibold"
        >
          {t.madeUp}
          {stop && (
            <span className="font-normal whitespace-nowrap text-muted">
              <span aria-hidden>
                {nth + 1}/{stops.length}
              </span>
              <span className="sr-only">{t.step(nth + 1, stops.length)}</span>
            </span>
          )}
        </p>

        <div
          ref={group}
          className={`fixed top-0 left-0 z-30 ${wide ? "" : "w-full"} ${where ? "tour-moves" : "opacity-0"}`}
          style={{
            width: wide ? GROUP * size : undefined,
            transform: `translate(${where?.left ?? 0}px, ${where?.top ?? 0}px)`,
          }}
        >
          {/* All of it grows alike, so its lines break as on a phone. */}
          <div className="mx-auto flex max-w-md flex-col gap-3 px-4" style={{ zoom: size }}>
            <div className="relative flex min-h-18 items-center">
              <div
                className="tour-elephant absolute bottom-0 size-18"
                style={{ left: onRight ? "calc(100% - 4.5rem)" : "0%" }}
              >
                <div key={steps} className={steps ? "tour-steps" : ""}>
                  <LogoMark
                    state={at === "end" ? "welcome" : speaks ? "hello" : "calm"}
                    className="size-18 rounded-2xl ring-3 ring-background"
                  />
                </div>
              </div>
              <div
                aria-live="polite"
                className={`flex flex-1 ${onRight ? "mr-22" : "ml-22 justify-end"}`}
              >
                <p
                  key={at}
                  id="tour-says"
                  className={`tour-says on-paper w-full rounded-3xl px-4 py-3 text-lg leading-snug font-semibold ${
                    onRight ? "origin-bottom-right rounded-br-none" : "origin-bottom-left rounded-bl-none"
                  }`}
                >
                  {said}
                </p>
              </div>
            </div>
            {at === "ask" ? (
              <Card>
                <button data-first type="button" className={primary} onClick={() => go(before, 1)}>
                  {t.goOnYes}
                </button>
                <button type="button" className={secondary} onClick={() => go(STOPS[0].id, 1)}>
                  {t.again}
                </button>
                <button type="button" className={quiet} onClick={leave}>
                  {t.skip}
                </button>
              </Card>
            ) : at === "end" ? (
              <End onBack={() => go(stops.at(-1)?.id ?? null, -1)} onLeave={leave} />
            ) : (
              <div className="on-paper flex flex-wrap items-center justify-end gap-1.5 rounded-4xl p-1.5">
                <button type="button" className={`${quiet} ${narrow} mr-auto px-2`} onClick={leave}>
                  {t.skip}
                </button>
                {/* Always there. It stays reachable at the first stop, so the focus isn't lost. */}
                <button
                  type="button"
                  aria-disabled={nth === 0}
                  className={`${secondary} ${small} aria-disabled:opacity-40`}
                  onClick={() => {
                    const to = stopAfter(at, -1, gone);
                    if (to) go(to, -1);
                  }}
                >
                  {words.back}
                </button>
                <button
                  data-first
                  type="button"
                  className={`${primary} ${small}`}
                  onClick={() => go(stopAfter(at, 1, gone), 1)}
                >
                  {words.next}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

function Shown({ screen }: { screen: Screen }) {
  const about = ABOUT[screen];
  if (about) return <PersonScreen id={String(about)} />;
  if (screen === "calendar") return <CalendarScreen openOn={null} added={{ yours: 0, others: 0 }} />;
  return screen === "settings" ? <SettingsScreen /> : <TodayScreen />;
}

function Card({ children }: { children: React.ReactNode }) {
  return <div className="on-paper flex flex-col gap-3 rounded-3xl p-5">{children}</div>;
}

/** On to a practice call, which rings nobody. Without a space, "Try it" as on the landing page. */
function End({ onBack, onLeave }: { onBack: () => void; onLeave: () => void }) {
  const words = useWords();
  const me = useMe();
  const asked = useAsked();
  return (
    <Card>
      <div data-first tabIndex={-1} className="flex min-h-16 flex-col gap-3 outline-none">
        {me && <p className="text-lg">{words.today.practice}</p>}
        {me && (
          <Link href="/ring" replace className={primary}>
            {words.practiceCall}
          </Link>
        )}
        {!me && asked && (
          <>
            <TryMammi />
            <TryIt to="/" />
          </>
        )}
      </div>
      <div className="flex gap-3">
        <button type="button" className={`${secondary} ${small} flex-1`} onClick={onBack}>
          {words.back}
        </button>
        <button type="button" className={`${secondary} ${small} flex-1`} onClick={onLeave}>
          {words.ring.notNowButton}
        </button>
      </div>
    </Card>
  );
}
