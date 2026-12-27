import app from "../../../app.config.json";
import { Elephant } from "@/components/logo/elephant";
import { still } from "@/lib/logo-motion";

/** A drawn phone that rings while its owner is busy. Nothing on it can be pressed. */
function Phone() {
  return (
    <div aria-hidden className="relative mx-auto h-104 w-full max-w-88 select-none md:h-120">
      <div className="absolute top-0 left-1/2 flex h-104 w-52 -translate-x-1/2 -rotate-3 flex-col items-center rounded-[2.2rem] border-[7px] border-[#1a1310] bg-[#8a5a34] px-4 pt-9 pb-7 text-white md:h-120 md:w-60">
        <span className="absolute top-2.5 h-1.5 w-14 rounded-full bg-[#1a1310]" />
        <svg viewBox="68 82 106 106" className="size-24 rounded-full bg-[#fff0cf] md:size-28">
          <circle cx="141" cy="108" r="9" fill="#5a5049" />
          <path d="M80 196C80 152 96 138 122 138C148 138 162 152 162 196Z" fill="#b8321f" />
          <path d="M106 140Q114 170 152 190" fill="none" stroke="#f2b134" strokeWidth="5" />
          <circle cx="122" cy="112" r="18" fill="#ad6f42" />
          <path d="M105 107C105 87 139 85 141 113C136 111 132 105 128 98C122 103 114 105 105 107Z" fill="#5a5049" />
          <path d="M112 119Q119 126 126 119" fill="none" stroke="#2b211b" strokeWidth="2.2" strokeLinecap="round" />
          <circle cx="112" cy="112" r="1.9" fill="#2b211b" />
          <circle cx="124" cy="112" r="1.9" fill="#2b211b" />
        </svg>
        <b className="mt-3 font-display text-3xl leading-tight font-semibold">Mammi</b>
        <span className="mt-auto flex w-full justify-between">
          <span className="relative flex size-16 items-center justify-center">
            <span className="press absolute inset-0 rounded-full border-4 border-white" />
            <span className="flex size-14 items-center justify-center rounded-full bg-danger">
              <Handset className="rotate-[135deg]" />
            </span>
          </span>
          <span className="flex size-16 items-center justify-center">
            <span className="flex size-14 items-center justify-center rounded-full bg-accent opacity-60">
              <Handset />
            </span>
          </span>
        </span>
      </div>
      <div className="slide-in on-paper absolute bottom-24 left-2 flex w-max items-center gap-3 rounded-3xl p-3 pr-6 text-left text-lg shadow-xl md:bottom-28 md:left-4 md:text-xl">
        <svg viewBox="0 0 100 100" className="size-12 shrink-0 rounded-xl bg-accent">
          <Elephant at={still("calm")} receiver="#fdf8f1" ground="#1f6b4f" />
        </svg>
        <span className="leading-snug font-semibold">Mammi left a message</span>
      </div>
    </div>
  );
}

function Handset({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`size-7 fill-white ${className}`}>
      <path d="M6.6 10.8a15 15 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1Z" />
    </svg>
  );
}

/** The phone line, which only the maker of the app has. It must never invite anyone to ring. */
export function Answers() {
  return (
    <section className="on-green">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 pt-10 pb-16 md:grid-cols-2 md:gap-6 md:px-12 md:pt-14 md:pb-24">
        <div>
          <h2 className="text-4xl leading-[1.05] font-semibold tracking-tight text-balance md:text-6xl">
            Can’t pick up? {app.name} answers your phone.
          </h2>
          <p className="mt-5 text-xl md:text-2xl">
            Decline a call, and it takes a message and sends you a summary. It says that it’s an AI
            and that the call is recorded.
          </p>
          <p className="mt-5 border-l-4 border-[#f2b134] pl-4 text-lg text-muted">
            For now this works on the maker’s phone only. Sarvam keeps the recording for a day.
          </p>
        </div>
        <Phone />
      </div>
    </section>
  );
}
