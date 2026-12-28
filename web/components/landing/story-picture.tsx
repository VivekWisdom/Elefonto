import { useId } from "react";
import { Elephant } from "@/components/logo/elephant";
import { HOLDING } from "@/lib/logo-motion";
import { pauseOffScreen } from "@/lib/on-screen";
import { draw, type Part, type Picture } from "@/lib/story-motion";
import { Cup } from "./string-phone";

const [DARK, CREAM, AMBER, GREEN, RED] = ["#2b211b", "#fdf8f1", "#f2b134", "#1f6b4f", "#b8321f"];
const LIT = "#fbe3a4"; // a room with its lamp on
const NIGHT = "#0f2b23";
/** A home is drawn 200 wide and 340 high, and its window sill is at 168. */
const HOME = "0 0 200 340";

/** Your flat in a tower in the city. */
function Tower({ part }: { part: (name: keyof Picture) => object }) {
  const id = useId();
  const windows = [24, 70, 116].flatMap((x) => [204, 252, 300].map((y) => [x, y]));
  return (
    <svg viewBox={HOME} className="absolute bottom-0 left-0 w-full overflow-visible">
      <path d="M-40 20H172V345H-40Z" fill="#c98f62" />
      <path d="M36 20V4H74V20M118 20V-14M108 -8H128" fill="#8a5a34" stroke="#8a5a34" strokeWidth="4" />
      <path d="M-40 20H172V32H-40Z" fill="#8a5a34" />
      {windows.map(([x, y]) => (
        <rect key={`${x} ${y}`} x={x} y={y} width="30" height="30" rx="3" fill="#6e4526" />
      ))}
      <path d="M-40 -16H176V345H-40Z" fill={NIGHT} {...part("dusk1")} clipPath={`url(#${id}-tower)`} />
      <g {...part("lamps")} fill={AMBER}>
        <rect x="70" y="204" width="30" height="30" rx="3" />
        <rect x="116" y="252" width="30" height="30" rx="3" />
        <rect x="24" y="300" width="30" height="30" rx="3" />
      </g>
      <clipPath id={`${id}-tower`}>
        <path d="M-40 20H36V4H74V20H172V345H-40Z" />
      </clipPath>
      <clipPath id={`${id}-your-room`}>
        <rect x="18" y="48" width="136" height="120" rx="8" />
      </clipPath>
      <g clipPath={`url(#${id}-your-room)`}>
        <rect x="18" y="48" width="136" height="120" fill={LIT} />
        <rect x="30" y="62" width="30" height="38" rx="3" fill="#fff" />
        <path d="M36 92L44 78L50 86L53 82L56 92Z" fill={GREEN} />
        <path d="M122 48V60M108 72Q108 60 122 60Q136 60 136 72Z" stroke={RED} strokeWidth="3" fill={RED} />
        <g {...part("you")}>
          <path d="M44 172C44 142 56 132 80 132C104 132 116 142 116 172Z" fill={GREEN} />
          <path d="M72 124H88V134Q80 142 72 134Z" fill="#a4683e" />
          <g transform="translate(80 126)">
            <g {...part("yourHead")}>
              <circle cx="0" cy="-19" r="18" fill="#bb7b4c" />
              <path d="M-19 -15C-22 -42 14 -46 19 -26C12 -24 4 -26 -2 -30C-6 -24 -12 -22 -13 -14Z" fill={DARK} />
              <circle cx="3" cy="-17" r="2" fill={DARK} />
              <circle cx="13" cy="-17" r="2" fill={DARK} />
              <g transform="translate(8 -9)">
                <path fill="none" stroke={DARK} strokeWidth="2.2" strokeLinecap="round" {...part("yourMouth")} />
              </g>
            </g>
          </g>
          <g {...part("yourPhone")}>
            <path d="M98 168Q112 164 108 148" stroke={GREEN} strokeWidth="13" strokeLinecap="round" fill="none" />
            <rect x="101" y="120" width="16" height="28" rx="3.5" fill={DARK} transform="rotate(12 109 134)" />
            <rect x="103" y="123" width="12" height="21" rx="1.5" fill="#fff" transform="rotate(12 109 134)" />
          </g>
        </g>
        <g {...part("laptop")}>
          <path d="M60 168L68 136H122L114 168Z" fill="#fff" stroke={DARK} strokeWidth="3" strokeLinejoin="round" />
          <circle cx="91" cy="152" r="4" fill={AMBER} />
        </g>
        <g {...part("bags")}>
          <path d="M70 128Q66 108 80 116Q82 100 92 114Q104 104 100 128Z" fill={GREEN} />
          <path d="M62 126H108L104 172H66Z" fill="#e0ab74" />
          <path d="M62 126L68 132L74 126L80 132L86 126L92 132L98 126L104 132L108 126" fill="none" stroke="#8a5a34" strokeWidth="2.5" />
        </g>
        <rect x="18" y="48" width="136" height="120" fill={NIGHT} {...part("yourDark")} />
      </g>
      <rect x="18" y="48" width="136" height="120" rx="8" fill="none" stroke={CREAM} strokeWidth="6" />
      <rect x="8" y="166" width="158" height="9" rx="3" fill={CREAM} />
    </svg>
  );
}

/** One marigold, around its middle. */
function Marigold({ at }: { at: object }) {
  return (
    <g {...at}>
      {[0, 45, 90, 135, 180, 225, 270, 315].map((turn) => (
        <circle key={turn} cx="0" cy="-7" r="5.4" fill="#f08a24" transform={`rotate(${turn})`} />
      ))}
      <circle r="7.5" fill={AMBER} />
      <circle r="3.4" fill="#f08a24" />
    </g>
  );
}

/** Mammi's house, with marigolds on the balcony. */
function House({ part }: { part: (name: keyof Picture) => object }) {
  const id = useId();
  return (
    <svg viewBox={HOME} className="absolute right-0 bottom-0 w-full overflow-visible">
      <path d="M30 60H240V345H30Z" fill="#f4d9ac" />
      <path d="M10 64L52 20H240V64Z" fill={RED} />
      <path d="M52 20L40 64M84 20L78 64M116 20L116 64M148 20L154 64M180 20L192 64" stroke="#8f2616" strokeWidth="4" fill="none" />
      <path d="M96 345V262Q96 236 122 236Q148 236 148 262V345Z" fill={GREEN} />
      <path d="M122 238V345" stroke="#174b3a" strokeWidth="3" />
      <circle cx="114" cy="296" r="3" fill={AMBER} />
      <path d="M92 230Q107 246 122 230Q137 246 152 230" fill="none" stroke="#f08a24" strokeWidth="5" strokeLinecap="round" strokeDasharray="1 7" />
      <path d="M170 252H200V292H170Z" fill="#a9794a" />
      <path d="M30 60H240V345H30ZM10 64L52 20H240V64Z" fill={NIGHT} {...part("dusk2")} />
      <clipPath id={`${id}-her-room`}>
        <rect x="46" y="72" width="138" height="96" rx="8" />
      </clipPath>
      <g clipPath={`url(#${id}-her-room)`}>
        <rect x="46" y="72" width="138" height="96" fill="#fff0cf" />
        <path d="M46 72H74Q72 110 46 128Z" fill="#e58a3c" />
        <path d="M184 72H160Q162 110 184 128Z" fill="#e58a3c" />
        <g {...part("her")}>
          <circle cx="139" cy="108" r="9" fill="#5a5049" />
          <path d="M84 172C84 146 96 136 120 136C144 136 156 146 156 172Z" fill={RED} />
          <path d="M104 138Q112 160 146 172H156C156 148 146 137 124 136Z" fill="#d9573f" />
          <path d="M104 138Q112 160 146 172" fill="none" stroke={AMBER} strokeWidth="4" />
          <path d="M112 128H127V138Q119 146 112 138Z" fill="#96592f" />
          <g transform="translate(120 130)">
            <g {...part("herHead")}>
              <circle cx="0" cy="-19" r="17" fill="#ad6f42" />
              <path d="M-16 -23C-15 -42 17 -44 18 -18C14 -20 10 -26 6 -32C0 -28 -8 -26 -16 -23Z" fill="#5a5049" />
              <path d="M-6 -36Q2 -40 12 -32" stroke="#cfc4b8" strokeWidth="2" fill="none" />
              <circle cx="-6" cy="-26" r="2" fill={RED} />
              <g fill="#fff" fillOpacity=".5" stroke={DARK} strokeWidth="1.7">
                <circle cx="-11" cy="-17" r="5" />
                <circle cx="1" cy="-17" r="5" />
                <path d="M6 -17L15 -19" />
              </g>
              <circle cx="-11.5" cy="-17" r="1.8" fill={DARK} />
              <circle cx="0.5" cy="-17" r="1.8" fill={DARK} />
              <g transform="translate(-6 -8)">
                <path fill="none" stroke={DARK} strokeWidth="2.2" strokeLinecap="round" {...part("herMouth")} />
              </g>
            </g>
          </g>
          <g {...part("tea")}>
            <path d="M98 168Q88 162 92 152" stroke="#d9573f" strokeWidth="12" strokeLinecap="round" fill="none" />
            <path d="M82 138H102L99 154H85Z" fill="#fff" stroke="#8a5a34" strokeWidth="2.5" />
            <path ref={pauseOffScreen} className="steam" d="M88 134Q85 129 88 125T88 116M96 134Q93 129 96 125T96 116" fill="none" stroke="#8a5a34" strokeOpacity=".6" strokeWidth="2" strokeLinecap="round" />
          </g>
          <g {...part("herPhone")}>
            <path d="M100 168Q88 164 90 152" stroke="#d9573f" strokeWidth="12" strokeLinecap="round" fill="none" />
            <rect x="82" y="122" width="16" height="28" rx="3.5" fill={DARK} transform="rotate(-12 90 136)" />
            <rect x="84" y="125" width="12" height="21" rx="1.5" fill="#fff" transform="rotate(-12 90 136)" />
          </g>
        </g>
        <rect x="46" y="72" width="138" height="96" fill={NIGHT} {...part("herDark")} />
      </g>
      <rect x="46" y="72" width="138" height="96" rx="8" fill="none" stroke={GREEN} strokeWidth="6" />
      {/* The stems stand behind the pot, so that they can grow out of it. */}
      <clipPath id={`${id}-pot`}>
        <path d="M130 60H220V150H130Z" />
      </clipPath>
      <g clipPath={`url(#${id}-pot)`}>
        <g {...part("stem")}>
          <path d="M174 160Q174 130 172 112M174 160Q180 140 190 128M174 160Q168 144 158 134" stroke="#2f8a63" strokeWidth="4" fill="none" strokeLinecap="round" />
          <path d="M174 142Q164 140 162 148M175 136Q184 134 187 142" stroke="#2f8a63" strokeWidth="5" fill="none" strokeLinecap="round" />
          <g transform="translate(172 110)"><Marigold at={part("bloom1")} /></g>
          <g transform="translate(191 126)"><Marigold at={part("bloom2")} /></g>
          <g transform="translate(157 132)"><Marigold at={part("bloom3")} /></g>
        </g>
      </g>
      <rect x="34" y="166" width="166" height="9" rx="3" fill={GREEN} />
      <path d="M158 146H190L186 168H162Z" fill="#c4552d" />
      <rect x="155" y="143" width="38" height="8" rx="2" fill="#d9683c" />
    </svg>
  );
}

const STARS = [[8, 12], [17, 30], [27, 9], [38, 22], [47, 6], [58, 27], [66, 11], [77, 20], [86, 7], [93, 31], [33, 38], [72, 40], [42, 33], [44, 47], [52, 13], [54, 42], [57, 36], [49, 28], [22, 44], [12, 48], [83, 45]];

/**
 * The two homes and the string between them, `p` scenes into the week. The words are beside it, so
 * screen readers skip it. `--home` is how wide each home is, `--out` how much of it is cut off at the
 * edge, and `--floor` how high the wall is that the elephant ducks behind. `small` is for a card.
 */
export function StoryPicture({ p, small, hello, news }: { p: number; small?: boolean; hello: string; news: string }) {
  const now: Record<string, Part> = draw(p);
  const part = (name: keyof Picture) => ({ ...now[name].set, style: now[name].style, "data-part": name });
  return (
    <div aria-hidden className="absolute inset-0 overflow-clip">
      <span {...part("sun")} className={`absolute left-[62%] rounded-full bg-[#fdf3d3] ${small ? "size-16" : "size-24 md:left-[66%] md:size-36"}`} />
      <span {...part("moon")} className={`absolute rounded-full bg-[#fdf8f1] shadow-[inset_-0.9rem_-0.3rem_0_#d8e2d6] ${small ? "left-[42%] size-12" : "left-[22%] size-14 md:left-[25%] md:size-20"}`} />
      <svg {...part("stars")} viewBox="0 0 100 60" preserveAspectRatio="xMidYMin slice" className="absolute inset-0 size-full" fill={CREAM}>
        {STARS.map(([x, y], n) => (
          <circle key={`${x} ${y}`} cx={x} cy={y} r={n % 3 ? 0.18 : 0.3} />
        ))}
      </svg>
      <div {...part("rain")} className="absolute inset-0">
        <span ref={pauseOffScreen} className="rain absolute -inset-y-24 inset-x-0" />
      </div>
      <div className="absolute bottom-(--floor) left-[calc(-1*var(--out))] h-px w-(--home)">
        <Tower part={part} />
      </div>
      <div className="absolute right-[calc(-1*var(--out))] bottom-(--floor) h-px w-(--home)">
        <House part={part} />
      </div>
      {/* From the string's ends down to the floor that he ducks behind. */}
      <div className="absolute inset-x-[calc(0.8*var(--home)-var(--out))] bottom-(--floor) h-[calc(0.955*var(--home))] [--elephant:calc(0.55*var(--home))]">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="thread absolute inset-x-0 top-0 h-[calc(0.7*var(--home))] w-full overflow-visible">
          <path {...part("string1")} className="thread-core" />
          <path {...part("string2")} className="thread-twist" />
        </svg>
        <div className="absolute -inset-x-40 -top-40 bottom-0 overflow-clip">
          <div {...part("elephant")} className="absolute inset-x-40 bottom-0 h-[calc(0.915*var(--elephant))]">
            <svg viewBox="0 0 100 91.5" className="elephant absolute bottom-0 overflow-visible">
              <Elephant at={HOLDING} receiver={DARK} ground={CREAM} />
            </svg>
          </div>
        </div>
        <Cup className="absolute -top-[calc(0.12*var(--home))] right-full w-[calc(0.24*var(--home))] text-[#fdf8f1]" />
        <Cup flip className="absolute -top-[calc(0.12*var(--home))] left-full w-[calc(0.24*var(--home))] text-[#c98f62]" />
        <span {...part("link")} className={`absolute -translate-1/2 rounded-full bg-white p-2 text-[#1f6b4f] shadow-lg ${small ? "" : "md:p-3"}`}>
          <svg viewBox="0 0 24 24" className={`fill-none stroke-current stroke-[2.6] ${small ? "size-6" : "size-6 md:size-9"}`} strokeLinecap="round">
            <path d="M10 14L14 10M9 9L6.5 11.5A3.9 3.9 0 0 0 12 17.5L14.5 15M15 15L17.5 12.5A3.9 3.9 0 0 0 12 6.5L9.5 9" />
          </svg>
        </span>
        <span {...part("hello")} className={`on-paper absolute bottom-[calc(0.53*var(--home))] left-1/2 -translate-x-1/2 rounded-3xl px-4 py-2 text-lg font-semibold shadow-lg ${small ? "w-max max-w-68 text-center leading-snug text-balance" : "whitespace-nowrap md:text-2xl"}`}>
          {hello}
        </span>
      </div>
      <span {...part("news")} className={`on-paper absolute right-3 bottom-[calc(var(--floor)+1.42*var(--home))] rounded-3xl rounded-br-none px-4 py-2 font-semibold whitespace-nowrap shadow-lg ${small ? "text-lg" : "text-xl md:right-[calc(0.72*var(--home))] md:text-3xl md:[&:not(:lang(en))]:text-2xl"}`}>
        {news}
      </span>
      <span className="absolute inset-x-0 bottom-0 h-(--floor) bg-[#1f6b4f]" />
    </div>
  );
}
