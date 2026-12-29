/** The judges' page. Always in English, as `/admin` is. Each line has to be true to the code. */
export const t = {
  title: "For judges",
  intro:
    "You get a space of your own, filled with a made-up family and friends. Nobody else sees what you do in it, so press anything you like.",
  name: "Username",
  password: "Password",
  open: "Open my space",
  opening: "Filling your space…",
  wrong: "That username or password isn’t right.",
  closed: "The judges’ space isn’t open.",
  often: "Too many tries. Wait ten minutes, then try again.",
  full: "No more spaces can be opened today. Try again tomorrow.",
  failed: "That didn’t work. Try again in a moment.",
  other: "This browser has another space open. It isn’t deleted.",
  again:
    "Sign in on another computer or phone and you get another space, filled the same way. It ends by itself after the judging.",

  routeTitle: "Five minutes with the app",
  madeUp: (name: string) =>
    `Everyone here is made up, and so are their chats. Only ${name} can be called: you play ${name} yourself.`,
  steps: (name: string) => [
    {
      title: "See what the AI passes on",
      text: `${name} talked to the AI while you were busy. Read the recap: what was shared, how ${name} seemed and what to ask next.`,
      to: "recap",
      go: `Open ${name}’s page`,
    },
    {
      title: "Tell the elephant",
      text: "On Today, press the elephant and say: “Remind me to call Nani on Sunday at six.” Then look in the calendar.",
      to: "/",
      go: "Open Today",
    },
    {
      title: "Answer a call",
      text: `Start a practice call and press “Open their side”. Answer as ${name}, say that you’re busy, and chat for a minute. Headphones help.`,
      to: "/ring?way=both",
      go: "Start a practice call",
    },
    {
      title: "Read the new recap",
      text: `A minute after the call it is on ${name}’s page. Tell the AI to keep something to itself, and it stays out.`,
      to: "recap",
      go: `Open ${name}’s page`,
    },
    {
      title: "Share the calls of a week",
      text: "The family is one circle, your friends are another. The family’s week is shared between you and Didi, by the times that suit each person.",
      to: "week",
      go: "Open the family’s week",
    },
  ],
  more: "With more time",
  moreText:
    "Read Nani’s letter on her page, change the language in Settings, or take the tour. What is promised, and what doesn’t work yet, is on the open page.",
  today: "Go to Today",
  openPage: "What works and what doesn’t",
  close: "To leave, press “Close this space” in Settings. Signing in again in this browser opens the same space.",
};
