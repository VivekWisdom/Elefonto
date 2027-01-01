import { dayAndMonth } from "@/lib/times";
import { en } from "@/lib/words/en";
import { adminLink } from "./link";

/**
 * Everything on the admin page. Only the owner reads it, so it is in English in every language and
 * isn't in `lib/words`. The counts keep the texts they had there, also in English.
 */
export const t = {
  title: adminLink.name,
  about: "Only you see this page.",
  settings: "Settings",
  notReady:
    "Nothing can be changed here yet: the database doesn’t have the tables of this page. Run “supabase db push” first.",
  failed: "That didn’t work. Look at how it is now, and try again.",
  soon: "It counts within a few seconds.",
  keep: "Leave it as it is",

  numbers: "Phone numbers",
  own: "Your number",
  /** When it belongs to another account. */
  first: "The first number",
  shared: "The shared number",
  forNamed: "For everyone you let use the phone line.",
  gone: "This number belongs to nobody. Its account was deleted, so nobody hears of calls to it. Link it to an account.",
  notSetUp: "It isn’t fully set up on the server.",
  missing: (names: string[]) => `Missing or wrong there: ${names.join(", ")}`,
  byServer: "Linked by a setting on the server.",
  unheard: (name: string) =>
    `Alerts reach nobody: ${name} has no browser with notifications and no phone with the app. That is also so when a caller needs help.`,
  alerts: (on: boolean) => `Alerts ${onOff(on)}`,
  join: (on: boolean) => `Join ${onOff(on)}`,
  onlyMine: (on: boolean) => `Only my people ${onOff(on)}`,
  link: "Link to another account",
  email: "The email they sign in with",
  firstSpace: "Link to the first space, which opens with the code",
  look: "Find the account",
  unknown: "Nobody has signed in with that email.",
  again: "That email belongs to another account now. Find it again.",
  linkTo: (name: string, email: string | null) => `Link this number to ${whose(name, email)}?`,
  stays: "People and saved numbers don’t move. They stay in the account they are in.",
  /** The agent says it when our server doesn't answer. */
  defaultName: "Then change the default name at Sarvam to the first name of this account: a caller hears it when our server doesn’t answer in time.",
  noJoin: "Join is off for this account. It rings the phone number that is set at Sarvam, and that one belongs to another account.",
  linkYes: (name: string) => `Link it to ${name}`,
  /** A server may have read the old link, or that there was none, and can't know that it changed. */
  linked: (name: string) =>
    `The number belongs to ${name} now. A server that can’t read this in time still answers for the account before it, for up to a day. Put the app online again: a new deployment makes all servers forget that account.`,

  features: "Features",
  featuresOff: (off: number) => (off ? `Features (${off} switched off)` : "Features"),
  on: "On",
  off: "Off",
  switchOn: "Switch on",
  switchOff: "Switch off",
  askOff: (name: string) => `Switch off “${name}” for everyone?`,
  elsewhere: "To be set up on the server first",

  inAll: "Accounts",
  newWeek: "New this week",
  callsToday: "Calls today",
  activeToday: "Active today",
  active7: "Active in 7 days",
  active28: "Active in 28 days",
  costToday: "Cost today",
  costMonth: "Cost this month",
  openFeedback: "Open feedback",
  faultsToday: "Faults today",

  costs: "Costs",
  notMeasured:
    "Costs aren’t measured yet: the database doesn’t have the tables for them. Run “supabase db push” first.",
  estimate: (read: string) =>
    `Our own estimate in rupees, before GST, with Sarvam’s prices of ${read}. Sarvam’s bill is what counts.`,
  measured: (since: string) => `Measured since ${since}.`,
  nothingUsed: "Nothing was used yet.",
  today: "Today",
  month: "This month",
  lately: "Last 28 days",
  eachDay: "Each day",
  chart: (most: string) => `Cost of each of the last 28 days. The highest is ${most}.`,
  highest: (most: string) => `Highest day: ${most}`,
  inNumbers: "All 28 days in numbers",
  byService: "By service, last 28 days",
  byFeature: "By feature, last 28 days",
  mostCostly: "Accounts that cost most, last 28 days",
  nobodys: "Nobody’s",
  whatIsNobodys:
    "Visitors, deleted accounts, and calls to the shared number that were for nobody on a list.",
  lessThan: "under ₹0.01",
  noPrice: "price not set",
  onlyMinutes: "minutes only",
  minutes: "minutes",
  requests: (count: number) => (count === 1 ? "1 request" : `${count.toLocaleString("en-IN")} requests`),
  units: {
    characters: "characters",
    tokens_in: "tokens in",
    tokens_cached: "tokens cached",
    tokens_out: "tokens out",
    pages: "pages",
    voices: "voices",
    minutes: "minutes",
    pulses: "times 30 seconds",
  },
  /** `Service` in the API. */
  services: {
    listening: "Speech to text",
    dictate: "Dictate",
    speech: "The AI’s voice",
    latest_speech: "Sarvam’s latest TTS model",
    own_voice: "Speaking in a copied voice",
    voice_copy: "Copying a voice",
    translation: "Translation",
    chat: "Sarvam 105B",
    prism: "Prism",
    open_model: "Open model for “This month”",
    pages: "Reading letters",
    phone_agent: "Phone agent",
    telephony: "Phone minutes",
    plan_agent: "Week plan agent",
    put_through: "Phone calls, after the AI has put the two through",
    livekit: "LiveKit, while the AI is in a call",
    unknown: "Another model",
  },
  /** `Feature` in `core/prices.py`: what it was for. */
  uses: {
    call: "Calls with the AI",
    recap: "Recaps",
    translation: "Recaps in another language",
    voice: "One’s own voice, and hearing the opening",
    elephant: "The elephant’s card",
    dictation: "Reminders and notes said aloud",
    letter: "Letters",
    questions: "Questions from recaps",
    month: "“This month”",
    messages: "Messages",
    week_plan: "Week plans",
    phone_line: "The phone line",
    ring_out: "Ringing ordinary phones",
    together: "Calls to ordinary phones",
    family_call: "Family calls",
    guard: "The guard that answers strangers",
    other: "Something else",
  },

  dailyLimit: "Daily limit",
  noTable:
    "No limit can be set yet: the database doesn’t have the table for it. Run “supabase db push” first.",
  forEveryone: "Everyone together, rupees a day",
  forEach: "Each account, rupees a day",
  visitorsToo:
    "Visitors have no amount of their own and count only in the one for everyone.",
  noneIfEmpty: "Empty means no limit.",
  usedToday: (cost: string) => `${cost} used today by everyone.`,
  wholeRupees: "Use whole rupees, from 1 to 10,00,000, or leave it empty.",
  save: "Save",
  saved: "Saved. It counts within a few seconds.",
  /** `names`: what has no price today. */
  uncounted: (names: string) =>
    `This is our own estimate${names && `, without ${names}, which have no price here`}. Costs are known only after use, so a limit is always passed by a little.`,
  whatStops:
    "Once it is reached, nothing new that costs money starts until midnight in India: AI calls, copying a voice, dictation, letters, translations.",
  whatGoesOn:
    "Always go on: calls that have begun, 112 and alerts, calls between two accounts, texts, your own number, and your account.",
  askLimit: (most: string, cost: string) => `Set ${most} a day? ${cost} is used today already.`,
  stopsNow: "Then nothing new that costs money starts for anyone but you until midnight in India.",
  setIt: "Set it",
  usedOf: (cost: string, most: string, percent: number) =>
    `${cost} of ${most} used today (${percent}%)`,
  limitReached:
    "Today’s limit is reached. For everyone but you, nothing new that costs money starts until midnight in India.",
  spentToday: "Today’s limit reached",
  /** In the middle of a sentence. */
  unpriced: {
    latest_speech: "Sarvam’s latest TTS model",
    voice_copy: "copying voices",
    plan_agent: "the week plan’s agent",
    livekit: "LiveKit",
  } as Record<string, string>,

  accounts: "Accounts",
  search: "Search by email",
  find: "Search",
  nobody: "No account has that in its email.",
  since: (day: string) => `Since ${day}`,
  admin: "Admin",
  mayUse: "May use the phone line",
  mayNot: "May not use the phone line",
  /** The first number is linked to them, and nobody allowed them more. */
  onlyFirst: "Has the first number, and no more",
  sortBy: "Sort by",
  sorts: { newest: "Newest", active: "Last active", cost: "Cost" },
  lastActive: (day: string) => `Last active ${day}`,
  costs28: (cost: string) => `${cost} in 28 days`,
  before: "Back",
  next: "Next",
  page: (page: number, pages: number) => `Page ${page} of ${pages}`,
  lastDay: "Last active",
  notSeen: "Not since we began to note it",
  callsMonth: "Calls started this month",
  noneReached: "No daily limit reached in the last 24 hours.",
  reached: (names: string[]) => `Daily limit reached in the last 24 hours: ${names.join(", ")}`,
  /** `Kind` in `core/limits.py`. */
  limits: {
    visit: "opening a space",
    call: "calls answered by the AI",
    clone: "copying a voice",
    listen: "hearing an opening",
    translate: "translated recaps",
    dictate: "saying a reminder or note aloud",
    month: "“This month”",
    letter: "reading letters",
    note: "notes about letters",
    invite: "invites",
    direct: "ringing other accounts",
    message: "messages in their own voice",
    heard: "messages heard or answered",
    text: "texts",
    timed_message: "words for calls at set times",
    together: "calls to ordinary phones",
    whatsapp_ask: "asking for calls on WhatsApp",
    direct_text: "texts to other accounts",
    plan: "week plans",
    change: "changes to a week plan",
    line: "calls to the shared number",
    ring_out: "ringing ordinary phones",
    feedback: "feedback",
    report: "reports",
    tell: "telling the elephant",
    speak: "the elephant’s spoken answers",
    live: "live talks with the elephant",
    card: "pressing or closing the elephant’s card",
    ask: "questions from recaps",
    trial_call: "practice calls",
    family: "family calls",
    guard: "calls that the guard answers",
    guard_turn: "sentences typed to the guard",
  },
  first50: "Not more than 50 are shown. Search for the others by email.",
  two: "Two accounts have this email, so nobody can tell which one is meant. Taking it back works, and counts for both.",
  give: "Allow it",
  take: "Take it back",
  askGive: (who: string) => `Let ${who} use the phone line? The AI can then ring phones for them.`,
  askTake: (who: string) => `Take the phone line away from ${who}?`,
  isDeactivated: "Deactivated",
  isActive: "Active",
  deactivate: "Deactivate",
  activate: "Activate again",
  askDeactivate: (who: string) => `Deactivate ${who}?`,
  whatDeactivates:
    "They can’t call, write to or invite anyone, the AI rings nobody for them, and links they sent stop. They only see one page that says so, where they can write to you, sign out or delete everything. Alerts that someone may need help still reach them. Nothing is deleted, and a talk that goes on isn’t cut. Whoever rings them only hears that their phone stays silent.",
  askActivate: (who: string) => `Activate ${who} again?`,
  whatActivates: "Everything works again at once. Calls at set times go out from the next one on.",
  noEmail: "This account has no email, so it can’t be changed here.",

  going: en.numbers.title,
  notCounted: "Spaces that were deleted are no longer counted.",
  health: "Health",
  database: "Database",
  fast: (ms: number) => `Answers in ${ms} ms`,
  noAnswer: "No answer",
  cleanUp: "Daily clean-up",
  notNoted: "Not since we began to note it",
  late: "The daily clean-up is late. What we promised to delete may still be there.",
  unused: "Spaces that nobody opens",
  unusedFirst: "Reminded once: gone within 15 days",
  unusedSecond: "Reminded twice: gone within 7 days",
  unusedNotTold: "Not told yet, so they stay",
  unusedAbout: "Only accounts. One that has something still to come or paid for stays, also after a reminder.",
  last7: "Last 7 days",
  onServer: (there: number, all: number) => `Settings on this server (${there} of ${all} set)`,
  onlyNames: "Whether each is set, never what is in it. The worker has its own.",
  settingGroups: {
    needed: "Always needed",
    voices: "Voices",
    phones: "Notifications and phones",
    line: "The phone line",
    ring_out: "Ringing ordinary phones",
    more: "Features",
  },
  yes: "Yes",
  no: "No",
  /** Beside those in `lib/words`. */
  faults: {
    costs: "Uses of Sarvam whose cost wasn’t noted",
    phone_day_full: "Days on which calls to phones reached their limit",
    payment: "Payments to look into, in Razorpay",
  },
  reports: (open: number) => (open ? `Reports (${open} open)` : "Reports"),
  aboutReports:
    "Texts between two accounts that one of them reported. You see a text only if they sent it along. The other one isn’t told.",
  nobodyReported: "Nobody has reported a text.",
  reportsNotReady:
    "The database doesn’t have the table for reports yet. Run “supabase db push” first.",
  wroteIt: (who: string) => `${who} wrote it`,
  reportedBy: (who: string) => `Reported by ${who}`,
  reasons: {
    harassment: "Harassment",
    fraud: "Fraud, or asking for money",
    threat: "A threat",
    other: "Something else",
  },
  noText: "The text wasn’t sent along.",
  brokenText: "The text was sent along, but it can’t be opened.",
  closeReport: "Close",
  askClose: "Close this report?",
  closingDeletes: "Its text is deleted at once, and the rest after 90 days. It can’t be opened again.",
  wrote: en.access.wrote,
  nobodyWrote: "Nobody has written yet.",
  done: "Done",
  markDone: "Mark as done",
  openAgain: "Open again",
  answer: "Answer",
  answerAgain: "Answer again",
  yourAnswer: "Your answer",
  whereTheyRead: "They read it in the app, in Settings. No email or notification is sent.",
  takesItsPlace: "It takes the place of the answer before.",
  sendAnswer: "Save the answer",
  cancel: "Cancel",
  answerRead: "Your answer, read",
  answerUnread: "Your answer, not read yet",
  testUsers: "Test users",
  noTestTable:
    "No test user can be made yet: the database doesn’t have the table for it. Run “supabase db push” first.",
  whatTests:
    "Each one signs in with a name and a password, and gets a space of their own with sample people. It ends after the last day.",
  judgesName: "The judges’ sign-in, shared by all of them. It is set on the server, so it can’t be changed here.",
  testName: "Username",
  testPassword: "Password, 16 characters or more",
  testUntil: "Last day",
  addTest: "Add this test user",
  sendThem: "Added. Send them this:",
  theirName: (name: string) => `Username: ${name}`,
  theirPassword: (password: string) => `Password: ${password}`,
  shownOnce: "Copy it now. The password isn’t shown again.",
  nameTaken: "That username is taken. Use another one.",
  tooManyTests: "There are 50 already. Remove one first.",
  notRight:
    "Use letters, numbers, dots and dashes for the username, 16 characters or more for the password, and a last day in the next 90 days.",
  until: (day: string) => `Until ${day}`,
  wasOver: (day: string) => `Ended on ${day}`,
  remove: "Remove",
  removeName: (name: string) => `Remove ${name}`,
  askRemove: (name: string) => `Remove ${name}?`,
  whatRemoves: "Nobody can sign in with it any more. A space that is open already stays until its last day.",
  removeIt: "Remove it",
  changes: "Changes",
  keptFor: "A line stays for one year. Nobody can change it.",
  didntGo: (what: string) => `Didn’t go through: ${what}`,
  noChanges: "Nothing has been changed here yet.",
  deleted: "a deleted account",
};

/** The section about the elephant on Today. The names are those of the API. */
export const elephant = {
  title: "The elephant",
  notReady:
    "Nothing is counted yet: the database doesn’t have the tables for it. Run “supabase db push” first. Trying a sentence works.",
  about: (since: string) =>
    `Counted since ${since}, for everyone together. Never who, never the words. Where someone may have been in danger, nothing is counted.`,
  nothingYet: "Nobody has told him anything in this time.",
  sentences: (count: number) => (count === 1 ? "1 sentence" : `${count.toLocaleString("en-IN")} sentences`),
  ofThem: (understood: number, told: number) => `${understood} of ${told} understood`,
  afterwards: "What they did then",
  what: {
    understood: "Understood at once",
    who: "Asked who was meant",
    again: "Asked for something else",
    cannot: "Said he can’t do that",
    silent: "Heard nothing",
    pressed: "Pressed the card",
    closed: "Closed the card",
    wrong: "Said “That’s wrong”",
  },
  byDay: "By day",
  byLanguage: "By language",
  byTask: "By task",
  few: "Others",
  fewHint:
    "One with fewer than five sentences is only in “Others”. Five can still all be from one person.",
  tasks: {
    call: "Call",
    remind: "Reminder",
    suggest: "Who to call",
    last_time: "Last time",
    talked: "We talked",
    not_today: "Not today",
    open: "Open a page",
    help: "Help",
    move: "Move a reminder",
    drop: "Take back",
    none: "No task",
  },
  outcomes: {
    danger: "Danger",
    card: "A card",
    who: "Asks who",
    unknown: "Name not on the list",
    by_hand: "Only by hand, with a link",
    not_here: "Can’t do that",
    one_thing: "One thing at a time",
    missed: "Not understood",
  },

  sent: (count: number) => `Sentences sent to you (${count})`,
  sentAbout:
    "Someone said that he was wrong, and chose to send this one sentence. It isn’t saved who it was. With few users you may still be able to guess. Each goes by itself after 30 days.",
  askDelete: "Delete this sentence?",
  delete: "Delete",
  deleted: "A sentence sent about the elephant: deleted",
  failed: "That didn’t work. Try again.",

  bench: "Try a sentence",
  benchAbout:
    "It takes the same steps as for a user, with your own people. Nothing is done, saved, counted or logged. It costs what a sentence of yours costs.",
  language: "Language of the screens",
  languageHint: "The language of the sentence is told from its letters, as for a user. This one counts when they don’t say.",
  say: "Say a sentence",
  working: "Working…",
  type: "Or type one",
  typeHint: "Dictate only takes sound, so for a typed one there is no form and no card.",
  read: "Look at it",
  ms: (ms: number) => `${ms} ms`,
  written: "1. Written down",
  leftOut: "Left out: Dictate only takes sound. This is what you typed.",
  tidied: "Tidied",
  rough: "It couldn’t be tidied, so this is what was heard",
  raw: "As heard, before names were spelled our way",
  noRaw: "Nothing apart from that",
  tookFor: (language: string) => `Taken for ${language}`,
  danger: "2. The check for danger",
  found: {
    danger: "Danger. 112 comes first, and he looks at nothing else.",
    no_danger: "No danger",
    unsure: "Nobody could tell, so 112 stands above the card and he does nothing by himself.",
  },
  howSure: (sure: string, from: string) => `Prism: ${sure}. From ${from} it counts as danger.`,
  noAnswer: "Prism gave no answer in time.",
  form: "3. The form Dictate filled in",
  noForm: "Empty",
  formPeople: (names: string) => `“person” counts: ${names || "nobody"}`,
  who: "4. Who was meant",
  notLooked: "Not looked at after danger.",
  nobody: "Nobody on your list.",
  practice: "for practice",
  chosen: "chosen in the form",
  inTidied: "As tidied:",
  inRaw: "As heard:",
  named: { sure: "named", maybe: "sounds like it", no: "not named" },
  clear: "beyond doubt",
  notClear: "not beyond doubt",
  alone: "5. Would he do it by himself?",
  wouldDo: "Yes",
  wouldAsk: "No, it waits for a press",
  onlyShape: "Only the shape of the sentence, without a form to compare it with",
  silentNow: "Spoken answers are off on the server, so for users it always waits for a press.",
  fits: (pattern: string) => `Fits: ${pattern}`,
  fitsNone: "Fits none of his patterns",
  patterns: {
    time_first: "a reminder, the time before the name",
    name_first: "a reminder, the name before the time",
    not_today: "not today",
    not_them_today: "not them today",
  },
  whyNot: {
    danger: "Danger was found, or nobody could tell.",
    no_card: "He asks something or can’t do it.",
    task: "This task always waits for a press.",
    practice: "The practice person can’t be put aside.",
    no_person: "It isn’t clear who is meant.",
    repeat: "It repeats.",
    note: "It has a note, which can be anything.",
    no_day: "There is no day.",
    no_time: "There is no time.",
    night: "It is for the hours after midnight, or was said then.",
    past: "That time is over.",
    unclear: "It is a question, breaks off, or has a sign that isn’t clear.",
    no_pattern: "Something in the sentence is left over.",
    other_time: "The words can mean another day or time than the form.",
  },
  card: "6. The card",
  noCard: "None without the form.",
  noText: "It opens a page.",
  fromToday: "About whoever Today suggests.",
  couldBe: (names: string) => `Could be: ${names}`,
};

/** The page with every feature and how to try it. What it says of each one is in `features.json`. */
export const testing = {
  title: "Features and how to test",
  admin: adminLink.name,
  list: "All features",
  all: "All features",
  counts: (on: number, off: number) => `${on} ready to try, ${off} switched off here.`,
  before: "Before you start",
  /** As `Part` in `api/test_steps.py`, in the order of the page. */
  parts: {
    people: "People and circles",
    calls: "Calls",
    ai: "What the AI brings back",
    phones: "Phones and numbers",
    messages: "Messages",
    week: "Today, calendar and week",
    kept: "What you keep",
    safety: "Stop, help and safety",
    space: "Your space and settings",
    new: "For someone new",
    owner: "For you as the owner",
  },
  off: "Switched off here",
  left: "Still to try",
  leftAbout:
    "Three made-up names take part. Vivek is you, on the laptop. Arun is the phone with the Android app, signed in with your second account. Pavan is an ordinary phone without the app. To ring Pavan’s phone, the page has to say “Their phone rings”. If it gives you a link to send, you’re with the wrong person. Go from the top: an emergency and a stop come last. Pavan’s phone can ring three times a day, and once a day at a set time.",
  leftMark: "Still to try",
  leftCount: (count: number) => (count === 1 ? "1 test still to do" : `${count} tests still to do`),
  latest: (day: string) => `New or changed last, on ${day}`,
  somethingOff: "Switched off on the admin page",
  since: (day: string) => `New or changed on ${day}`,
  missing: "Still missing here:",
  switchedOff: "Switched off on the admin page:",
  bring: "You need:",
  steps: "How to test",
  good: "Then this has to be true",
  thorough: "Thorough test",
  thoroughAbout: "For when the steps above went well. Do them one at a time, in this order.",
  then: "Has to happen:",
  start: "Start here",
  changed: "What was changed",
  rules: "For every test",
  ruleLines: [
    "Use two browsers, or a normal and a private window: one is you, the other is the person you call.",
    "Wear headphones, or the two sides echo.",
    "Use made-up names and stories. What you say to the AI goes to Sarvam, and each call costs a little.",
    "Everything here is apart from the live site: other accounts, other data.",
    "Never press the button to call 112. It rings the real emergency number.",
  ],
  offWhy: "What is off here, and why",
  waits: {
    setting: "Only a setting of ours is missing",
    app: "A setting and a new Android app",
    outside: "Something outside is missing: an account, a number or an agent",
  },
  version: (version: string) =>
    `Website version ${version}. It updates itself with every push to the branch staging. The AI in calls runs apart from it, with settings of its own, and is updated by hand.`,
};

export type FeatureName =
  | "phone_alerts"
  | "join"
  | "shared_line"
  | "ring_out"
  | "timed_calls"
  | "bring_in"
  | "free_notice"
  | "own_voice"
  | "chat"
  | "tell"
  | "words"
  | "questions"
  | "plan_agent"
  | "live_mammi"
  | "family_call"
  | "together"
  | "whatsapp"
  | "missed_calls"
  | "phone_money"
  | "own_line"
  | "guard"
  | "long_calls"
  | "lasting_memory"
  | "unused_spaces"
  | "missed_line"
  | "reports";

/** Its name, what stops when it is switched off, and what the server needs to have it at all. */
export const FEATURES: Record<FeatureName, { name: string; stops: string; needs: string }> = {
  phone_alerts: {
    name: "Phone alerts",
    stops: "Nobody is told that someone is on the phone line. A call for help still alerts them.",
    needs: "LINE_ALERTS or SHARED_LINE_ALERTS",
  },
  join: {
    name: "Join a phone call",
    stops: "Nobody can join a call on the phone line, also not one that is going on.",
    needs: "LINE_JOINS",
  },
  shared_line: {
    name: "The shared number",
    stops: "Callers hear that the number can’t take messages now, and to call 112 in danger.",
    needs: "LINE_SHARED or SHARED_LINE_ON",
  },
  ring_out: {
    name: "Ringing ordinary phones",
    stops: "The AI rings no ordinary phone.",
    needs: "RING_OUT and the settings that begin with it",
  },
  timed_calls: {
    name: "Calls at set times",
    stops: "No new ones can be set, and none that were set go out. What was said can still be read and deleted.",
    needs: "TIMED_CALLS, TIMED_CALLS_AGENT_VERSION, TIMER_SECRET, WORDS_KEY and all that ringing ordinary phones needs",
  },
  bring_in: {
    name: "Set-time calls that bring the user in",
    stops: "No new ones can be set, and none go out. On a call that is going on nobody is connected any more. Two who already talk aren’t cut off.",
    needs: "BRING_ME_IN, a version of the agent, and all that calls at set times need. To talk in the app also TOGETHER_SIP",
  },
  free_notice: {
    name: "“Free now” for calls by link",
    stops: "Nobody is told outside the page of a call that somebody is free. That page still asks them to join.",
    needs: "FREE_NOTICE, for the website and for the voice worker",
  },
  own_voice: {
    name: "Messages in one’s own voice",
    stops: "Nobody can make a new one. Links that were sent still work, and answers still come.",
    needs: "OWN_VOICE_MESSAGES and WORDS_KEY",
  },
  chat: {
    name: "Texts in the chat",
    stops: "Nobody can send a new text. What is there stays, and answers still come.",
    needs: "CHAT and WORDS_KEY",
  },
  tell: {
    name: "The elephant’s card on Today",
    stops: "Nobody can tell him what to do. What was saved with it stays.",
    needs: "TELL",
  },
  words: {
    name: "Saving the words of chats",
    stops: "Nothing more is written down. Everyone can still read and delete what they have.",
    needs: "KEEP_WORDS and WORDS_KEY",
  },
  questions: {
    name: "Questions from recaps",
    stops: "The question before a call comes from the fixed list.",
    needs: "OWN_QUESTIONS",
  },
  plan_agent: {
    name: "Changing the week plan with a sentence",
    stops: "Plans are still made, but nobody can change one with a sentence.",
    needs: "PLAN_AGENT_ID",
  },
  live_mammi: {
    name: "The live made-up Mammi",
    stops: "Nobody can ring her live. The recorded call stays, and so does playing both sides.",
    needs: "PRACTICE_ACTOR, which must not be 0",
  },
  family_call: {
    name: "Family calls",
    stops: "Nobody can start one, and the AI joins none. People with a link can still talk to each other.",
    needs: "FAMILY_CALL and the migration `family_calls`",
  },
  together: {
    name: "Calls to ordinary phones",
    stops: "Nobody can ring an ordinary phone to talk. Calls that go on aren’t cut off.",
    needs: "TOGETHER, TOGETHER_AGENT_VERSION, TOGETHER_SIP, WORDS_KEY and all that ringing ordinary phones needs",
  },
  whatsapp: {
    name: "Calls on WhatsApp",
    stops: "Nobody can be rung or asked on WhatsApp. A no that comes from there still counts.",
    needs: "WHATSAPP and the settings that begin with it, WORDS_KEY and the phone line",
  },
  missed_calls: {
    name: "Missed calls",
    stops: "Nobody is told of a missed call. The number still never picks up.",
    needs: "MISSED_CALLS, MISSED_NUMBER, MISSED_SECRET and the phone line",
  },
  phone_money: {
    name: "Plans for calls to phones",
    stops: "Nobody can buy one. Minutes that were paid for can still be used.",
    needs: "PHONE_MONEY, and Razorpay’s three settings to be paid",
  },
  own_line: {
    name: "Calls to phones through our own line",
    stops: "No ordinary phone rings through our own line. The other ways to a phone stay, and calls that go on aren’t cut off.",
    needs: "DIAL, DIAL_TRUNK, WORDS_KEY and the phone line",
  },
  guard: {
    name: "The guard that answers strangers",
    stops: "It answers no new call, and a stranger’s message gets no warning that it may be fraud. What it did can still be read.",
    needs: "GUARD, and the migration `scam_guard`",
  },
  long_calls: {
    name: "Alerts for long calls",
    stops: "No new alert goes out, and nobody new can switch it on. Those who have it read that it is paused.",
    needs: "LONG_CALLS, the migration `long_calls`, and an Android app that is built with it",
  },
  lasting_memory: {
    name: "Remembering people for longer",
    stops: "Nothing new is remembered beyond the last chats, and the AI doesn’t use what is there. It can still be read and deleted.",
    needs: "LASTING_MEMORY for the website and the voice worker, WORDS_KEY, and the migration `lasting_memory`. Never take the setting away again, only switch it off here: it keeps deleted lines from coming back",
  },
  unused_spaces: {
    name: "Deleting spaces that nobody opens",
    stops: "No reminder goes out and no unused space is deleted. No screen speaks of it. The time without use goes on counting.",
    needs: "UNUSED_SPACES, CRON_SECRET, and the migration `unused_spaces`",
  },
  missed_line: {
    name: "The line about a missed call",
    stops: "Nobody is told outside the app that they missed a call in it. Today still shows it.",
    needs: "WEB_PUSH_KEY for browsers, or FCM_SERVICE_ACCOUNT for phones",
  },
  reports: {
    name: "Reporting a text",
    stops: "Nobody can report a new one. Those that are here stay, and can be closed.",
    needs: "CHAT and WORDS_KEY",
  },
};

const onOff = (on: boolean) => (on ? "on" : "off");

export const whose = (name: string, email: string | null) => (email ? `${name} (${email})` : name);

/** One line of the log. For accounts it has their email of today, or null once they are deleted. */
export type Change = {
  at: string;
  by: string | null;
  what: string;
  about: string | null;
  old: string | null;
  new: string | null;
};

export function changed(change: Change): string {
  const { what, about, old, new: now } = change;
  if (what.startsWith("failed:")) {
    return t.didntGo(changed({ ...change, what: what.slice("failed:".length) }));
  }
  const [kind, key] = what.split(":");
  if (kind === "feature") {
    const name = key in FEATURES ? FEATURES[key as FeatureName].name : key;
    return `${name}: ${old} → ${now}`;
  }
  if (kind === "line") {
    const number = key === "first" ? t.first : t.shared;
    return `${number}: ${old ?? t.deleted} → ${now ?? t.deleted}`;
  }
  if (kind === "budget") {
    const amount = (value: string | null) => (/^\d+$/.test(value ?? "") ? `₹${value}` : value);
    const name = key === "everyone" ? t.forEveryone : t.forEach;
    return `${name}: ${amount(old)} → ${amount(now)}`;
  }
  if (kind === "sentence") return elephant.deleted;
  if (kind === "report") return `Report ${key}: ${now}`;
  if (kind === "feedback") return `Feedback ${key}: ${now}`;
  if (kind === "test_user") return now === "removed" ? "A test user was removed" : `A test user was added, ${now}`;
  if (what === "deactivated") {
    const who = about ?? t.deleted;
    return now === "yes" ? `Deactivated ${who}` : `Activated ${who} again`;
  }
  if (what === "phone_access") return `Phone line for ${about ?? t.deleted}: ${old} → ${now}`;
  return `${what}: ${old} → ${now}`;
}

export function when(at: string) {
  const moment = new Date(at);
  const time = moment.toLocaleTimeString(en.locale, { hour: "numeric", minute: "2-digit" });
  return `${day(at)}, ${time}`;
}

export const day = (at: string) =>
  `${dayAndMonth(new Date(at), en)} ${new Date(at).getFullYear()}`;

/** Of a day in India, such as "2026-12-28", which is no moment. */
export const dayOf = (date: string) => day(`${date}T12:00:00Z`);
