import { pauseOffScreen } from "@/lib/on-screen";

const [DARK, AMBER, RED] = ["#2b211b", "#f2b134", "#b8321f"];

type Part = "her" | "herHead" | "herMouth" | "tea" | "herPhone";

/** Mammi, from the shoulders up, as she stands at her window in the story and in the practice call. */
export function Her({ part }: { part: (name: Part) => object }) {
  return (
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
  );
}

/** One marigold, around its middle. */
export function Marigold({ at }: { at: object }) {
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
