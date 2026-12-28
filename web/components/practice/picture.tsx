import { useId } from "react";
import { Her, Marigold } from "@/components/mammi";
import type { Scene } from "@/lib/practice/story";

const [GREEN, AMBER] = ["#1f6b4f", "#f2b134"];
const SMILE = "M-5 -1Q0 4 5 -1";

/** Mammi at her window, with tea until the phone rings. The words beside it say how the call goes. */
export function AtHerWindow({ scene, speaking, className }: { scene: Scene; speaking: boolean; className: string }) {
  const id = useId();
  const onPhone = !["before", "ringing", "talked", "recap"].includes(scene);
  const parts = {
    her: {},
    herHead: { transform: `rotate(${onPhone ? -6 : 0})` },
    herMouth: speaking ? { d: "M-4 0Q0 8 4 0Z", fill: "#2b211b", className: "speaks" } : { d: SMILE },
    tea: { opacity: onPhone ? 0 : 1 },
    herPhone: { opacity: onPhone ? 1 : 0 },
  };
  return (
    <svg viewBox="40 64 160 116" aria-hidden className={className}>
      <clipPath id={id}>
        <rect x="46" y="72" width="138" height="96" rx="8" />
      </clipPath>
      <g clipPath={`url(#${id})`}>
        <rect x="46" y="72" width="138" height="96" fill="#fff0cf" />
        <path d="M46 72H74Q72 110 46 128Z" fill="#e58a3c" />
        <path d="M184 72H160Q162 110 184 128Z" fill="#e58a3c" />
        <Her part={(name) => parts[name]} />
      </g>
      <rect x="46" y="72" width="138" height="96" rx="8" fill="none" stroke={AMBER} strokeWidth="5" />
      <path d="M174 160Q174 130 172 112M174 160Q180 140 190 128M174 160Q168 144 158 134" stroke="#7fb79c" strokeWidth="4" fill="none" strokeLinecap="round" />
      <g transform="translate(172 110)"><Marigold at={{}} /></g>
      <g transform="translate(190 126)"><Marigold at={{ transform: "scale(.86)" }} /></g>
      <g transform="translate(157 132)"><Marigold at={{ transform: "scale(.78)" }} /></g>
      <rect x="40" y="167" width="160" height="8" rx="3" fill={AMBER} stroke={GREEN} />
      <path d="M158 146H190L186 168H162Z" fill="#c4552d" />
      <rect x="155" y="143" width="38" height="8" rx="2" fill="#d9683c" />
    </svg>
  );
}
