import app from "../../../app.config.json";
import { card } from "@/lib/ui";

/** Outlines on a 24 by 24 grid. */
type Card = { icon: string[]; title: string; text: string };

/** Each is true to the code, and said in full further down the page. */
const PROMISES: Card[] = [
  {
    icon: ["M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z", "M6 11a6 6 0 0 0 12 0", "M12 17v4", "M4 4l16 16"],
    title: "Never the sound.",
    text: `This app doesn’t record calls. Only some calls over an ordinary phone line are different: Sarvam records those, as described below.`,
  },
  {
    icon: ["M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18Z", "M12 7v5l3.5 2"],
    title: "You choose how long.",
    text: `With an account, the words of a chat with ${app.name} AI are kept for 30 days. Make it a year, until you delete them, or not at all.`,
  },
  {
    icon: ["M8 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8Z", "M12 12h9v4", "M17 12v3"],
    title: "Locked with your own key.",
    text: "Our team doesn’t read it. The app holds the key, because it has to open the words for you.",
  },
  {
    icon: ["M4 5h16v11h-9l-4 4v-4H4Z", "M9 10.5l2 2l4-4"],
    title: "They decide too.",
    text: "Before the chat they’re told that it’s written down. They can say no and still talk, and can delete what was written.",
  },
];

const WHAT_IF: [string, string][] = [
  [
    `What if Mammi tells ${app.name} AI a secret?`,
    "If Mammi asks to keep it private, it’s left out of what you get, and nothing tells you that something is missing. AI models check for this. When they’re unsure they leave it out, but they can miss one.",
  ],
  [
    `What if someone doesn’t want ${app.name} AI any more?`,
    `They say “stop calling me”, and you can’t call them from here any more. Said on a phone number that ${app.name} AI answers, or when we aren’t sure we heard it right, it pauses our calls until you’ve asked them.`,
  ],
  [
    `What if I leave ${app.name}?`,
    "Press “Delete everything about me” in Settings. Your people, recaps, written chats and copied voices go. What you wrote to someone with an account stays with them. What Sarvam has kept of the calls isn’t in our hands.",
  ],
];

export function Promises() {
  return (
    <>
      <ul className="grid gap-4 sm:grid-cols-2">
        {PROMISES.map(({ icon, title, text }) => (
          <li key={title} className={`${card} flex flex-col gap-2`}>
            <svg
              viewBox="0 0 24 24"
              aria-hidden="true"
              className="size-9 fill-none stroke-accent stroke-2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              {icon.map((d) => (
                <path key={d} d={d} />
              ))}
            </svg>
            <h2 className="text-2xl font-semibold">{title}</h2>
            <p className="text-lg">{text}</p>
          </li>
        ))}
      </ul>
      <p className="font-semibold">We don’t sell what you say, and we don’t train AI on it.</p>
      <dl className="flex flex-col gap-4">
        {WHAT_IF.map(([question, answer]) => (
          <div key={question}>
            <dt className="font-semibold">{question}</dt>
            <dd>{answer}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
