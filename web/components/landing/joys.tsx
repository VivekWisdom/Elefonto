import { usePage } from "./in-language";
import type { PageWords } from "./page-words";
import { Cup } from "./string-phone";

/** What else the app does, as cards: a row to swipe on a phone, side by side on a wide screen. */

type Joy = {
  name: "ring" | "share" | "letters" | "calendar" | "month";
  colour: string;
  art: (t: PageWords) => React.ReactNode;
};

const JOYS: Joy[] = [
  {
    name: "ring",
    colour: "bg-accent",
    art: () => (
      <span className="flex w-full max-w-60 items-center">
        <Cup className="w-16 text-[#fdf8f1]" />
        <span className="h-1.5 flex-1 bg-[#f2b134]" />
        <Cup flip className="w-16 text-[#e0ab74]" />
      </span>
    ),
  },
  {
    name: "share",
    colour: "bg-[#8a5a34]",
    art: ({ days, more, you }) => (
      <span className="flex flex-col gap-1.5 text-lg font-semibold">
        {[
          [days[1], more.kavya],
          [days[3], more.papa],
          [days[6], you],
        ].map(([day, who]) => (
          <span key={day} className="flex w-44 justify-between rounded-xl bg-white px-4 py-0.5 text-[#2b211b]">
            {who} <span className="text-muted">{day}</span>
          </span>
        ))}
      </span>
    ),
  },
  {
    name: "letters",
    colour: "bg-[#f2b134]",
    art: () => (
      <svg viewBox="0 0 120 84" className="w-36" aria-hidden>
        <rect x="22" y="2" width="76" height="60" rx="4" fill="#fff" />
        <path d="M32 16H88M32 27H80M32 38H86" stroke="#1f6b4f" strokeWidth="4" strokeLinecap="round" />
        <path d="M6 34L60 62L114 34V74Q114 82 106 82H14Q6 82 6 74Z" fill="#b8321f" />
        <path d="M6 76L48 54M114 76L72 54" stroke="#fdf8f1" strokeOpacity=".5" strokeWidth="3" />
      </svg>
    ),
  },
  {
    name: "calendar",
    colour: "bg-[#1a1310]",
    art: () => (
      <span className="flex gap-1.5 text-lg font-semibold">
        {[11, 12, 13, 14].map((day) => (
          <span
            key={day}
            className={`flex h-14 w-9 items-center justify-center rounded-xl ${day === 13 ? "-translate-y-2 bg-[#f2b134] text-[#2b211b]" : "bg-white/20 text-white"}`}
          >
            {day}
          </span>
        ))}
      </span>
    ),
  },
  {
    name: "month",
    colour: "bg-[#b8321f]",
    art: ({ more }) => (
      <span className="relative block h-24 w-36">
        <span className="absolute inset-0 rotate-6 rounded-2xl bg-white/40" />
        <span className="absolute inset-0 -rotate-3 rounded-2xl bg-white/70" />
        <span className="absolute inset-0 flex flex-col justify-center gap-1 rounded-2xl bg-white px-4 text-[#2b211b]">
          <b className="text-lg">{more.december}</b>
          <span className="h-2 w-24 rounded bg-[#f2b134]" />
          <span className="h-2 w-16 rounded bg-[#f2b134]" />
        </span>
      </span>
    ),
  },
];

export function Joys() {
  const { t } = usePage();
  return (
    <section className="pt-16 pb-12 md:pt-24 md:pb-20">
      <h2 className="mx-auto max-w-6xl px-6 text-4xl font-semibold tracking-tight md:px-12 md:text-5xl">
        {t.more.title}
      </h2>
      <ul
        // Focusable, so that the row can be scrolled with the keyboard.
        tabIndex={0}
        aria-label={t.more.title}
        className="mx-auto mt-8 flex max-w-6xl snap-x snap-mandatory scroll-px-6 gap-4 overflow-x-auto md:scroll-px-12 px-6 pb-4 focus-visible:outline-4 focus-visible:outline-foreground lg:grid md:px-12 lg:grid-cols-5 lg:gap-5 lg:overflow-visible"
      >
        {JOYS.map(({ name, colour, art }) => (
          <li
            key={name}
            className="joy flex w-[72%] max-w-72 shrink-0 snap-start flex-col overflow-clip rounded-3xl bg-white lg:w-auto"
          >
            <span
              aria-hidden
              className={`joy-art flex h-44 items-center justify-center px-4 ${colour}`}
            >
              {art(t)}
            </span>
            <h3 className="p-5 text-2xl leading-tight font-semibold wrap-break-word text-balance [&:is(:lang(ta),:lang(ml))]:p-4 [&:is(:lang(ta),:lang(ml))]:text-xl lg:[&:is(:lang(ta),:lang(ml))]:text-lg">{t.more[name]}</h3>
          </li>
        ))}
      </ul>
    </section>
  );
}
