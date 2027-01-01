import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

/**
 * Runs a component in Node: its own code, hooks and buttons, without a browser. It knows only the
 * hooks that the pages under test use, and any other one is an error here.
 */

const root = new URL("../../", import.meta.url);
const fake = (code: string) => `data:text/javascript,${encodeURIComponent(code)}`;
const instead: Record<string, string> = {
  react: fake(`const at = () => globalThis.testHooks;
    export const useState = (first) => at().useState(first);
    export const useEffect = (run, on) => at().useEffect(run, on);
    export const useCallback = (made, on) => {
      const [kept] = at().useState(() => ({ made, on }));
      if (on.some((one, i) => !Object.is(one, kept.on[i]))) Object.assign(kept, { made, on });
      return kept.made;
    };
    export const useRef = (first) => at().useState(() => ({ current: first }))[0];
    export const useId = () => at().useState(() => "id" + Math.random())[0];
    export const Fragment = (props) => props.children;
    export const Suspense = (props) => props.children;
    export const createContext = () => null;
    const missing = () => { throw new Error("lib/testing/screen.ts has no such hook yet"); };
    export const useSyncExternalStore = (watch, get) => {
      const [, changed] = at().useState(0);
      at().useEffect(() => watch(() => changed((now) => now + 1)), [watch]);
      return get();
    };
    export { missing as useContext, missing as useMemo };`),
  "next/navigation": fake(`export const useRouter = () => globalThis.testHooks.router;
    export const usePathname = () => globalThis.testHooks.path;
    export const notFound = () => { throw new Error("not found"); };`),
  // What is loaded only once it is needed. A test that needs it says what stands there.
  "next/dynamic": fake("export default () => () => null;"),
  "next/link": fake("export default (props) => ({ type: 'a', props });"),
  // The real one follows a language that is kept in the browser.
  "@/components/screens": fake(`export const useWords = () => globalThis.testHooks.words;
    export const useScreenLanguage = () => "en";
    export const Screens = (props) => props.children;
    export const Small = () => null;
    export const remembered = () => globalThis.testHooks.words.language ?? "en";
    export const useChosenLanguage = remembered;
    export const remember = () => {};
    export const LanguageChoice = () => null;
    export const useAsked = () => globalThis.testHooks.me !== "not known yet";
    export const useMe = () => (useAsked() ? globalThis.testHooks.me : null);
    const ask = () => { globalThis.testHooks.askedAgain = (globalThis.testHooks.askedAgain ?? 0) + 1; };
    export const useAskAgain = () => ask;`),
  // Tests see the phone.
  "@/components/wide": fake("export const useWide = () => false; export const WidePages = (props) => props.children;"),
  // A drawing that moves, which is tested by itself.
  "@/components/logo/logo-mark": fake("export const LogoMark = () => null;"),
  "@/components/hello": fake("export const Hello = () => null;"),
  // The room of a live talk. A test is the other side of it.
  "@/lib/live-elephant": fake("export const talkToHim = (...given) => globalThis.testLive(...given);"),
  // Only for someone without a space, and it brings half the app with it.
  "./welcome": fake("export const Welcome = () => null;"),
};
instead["./screens"] = instead["@/components/screens"];
instead["./logo/logo-mark"] = instead["@/components/logo/logo-mark"];

/** For one test file, before it loads a page: a module of ours that would need a real call, for example. */
export function replace(name: string, code: string) {
  instead[name] = fake(code);
}

const ours = (url?: string) => url?.startsWith(root.href) && !url.includes("/node_modules/");

registerHooks({
  resolve(name, context, next) {
    if (!ours(context.parentURL)) return next(name, context);
    if (instead[name]) {
      return { url: instead[name], shortCircuit: true };
    }
    if (!name.startsWith("@/") && !name.startsWith(".")) return next(name, context);
    const base = name.startsWith("@/") ? new URL(name.slice(2), root) : new URL(name, context.parentURL);
    for (const ending of ["", ".ts", ".tsx", "/index.ts"]) {
      const url = pathToFileURL(fileURLToPath(base) + ending).href;
      try {
        readFileSync(new URL(url));
        return { url, shortCircuit: true };
      } catch {
        // not this one, or a folder
      }
    }
    return next(name, context);
  },
  load(url, context, next) {
    // Next reads a JSON file without being told that it is one. Node wants to be told.
    if (/^file:[^?]*\.json$/.test(url) && !url.includes("/node_modules/") && !context.importAttributes?.type) {
      const source = `export default ${readFileSync(new URL(url), "utf8")}`;
      return { format: "module", source, shortCircuit: true };
    }
    if (!ours(url) || !/\.tsx?$/.test(url)) return next(url, context);
    const compilerOptions = {
      jsx: ts.JsxEmit.ReactJSX,
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ESNext,
    };
    const { outputText } = ts.transpileModule(readFileSync(new URL(url), "utf8"), { compilerOptions });
    return { format: "module", source: outputText, shortCircuit: true };
  },
});

type Effect = () => unknown;
type Props = Record<string, unknown> & { children?: unknown };
type Element = { type: unknown; props: Props; key?: string | null };
export type Shown = { tag: string; props: Props; text: string };

export async function screen(component: unknown, props: Props, words: unknown, me: unknown = null, path = "/") {
  const state = new Map<string, unknown>();
  const effects = new Map<string, { on?: unknown[]; run: Effect; end?: Effect }>();
  const went: string[] = [];
  let place = "";
  let count = 0;
  let stale = true;
  let due: string[] = [];
  let shown: Shown[] = [];
  let focused = "";
  let tall = 0; // the height of every element
  let written: string[] = []; // what is on the screen as text, in order

  const hooks = {
    words,
    path,
    me,
    router: {
      push: (path: string) => went.push(path),
      replace: (path: string) => went.push(path),
      back: () => went.push("back"),
    },
    useState(first: unknown) {
      const key = `${place}#${count++}`;
      if (!state.has(key)) state.set(key, typeof first === "function" ? first() : first);
      const set = (to: unknown) => {
        const next = typeof to === "function" ? to(state.get(key)) : to;
        if (Object.is(next, state.get(key))) return; // as React does
        state.set(key, next);
        stale = true;
      };
      return [state.get(key), set];
    },
    useEffect(run: Effect, on?: unknown[]) {
      const key = `${place}#${count++}`;
      const before = effects.get(key);
      if (on && before?.on?.every((one, at) => Object.is(one, on[at]))) return;
      effects.set(key, { on, run, end: before?.end });
      due.push(key);
    },
  };

  const element = (tag: string) => ({
    tag,
    focus: () => (focused = tag),
    setAttribute: () => null,
    scrollIntoView: () => null,
    offsetHeight: tall,
  });

  function start(key: string) {
    const effect = effects.get(key)!;
    effect.end?.();
    const end = effect.run();
    effect.end = typeof end === "function" ? (end as Effect) : undefined;
  }

  function draw(node: unknown, path: string): string {
    if (Array.isArray(node)) return node.map((one, at) => draw(one, `${path}.${at}`)).join("");
    if (typeof node === "string" || typeof node === "number") {
      written.push(String(node));
      return String(node);
    }
    if (!node || typeof node !== "object") return "";
    const { type, props: given, key } = node as Element;
    const here = `${path}/${key ?? ""}`;
    if (typeof type === "function") {
      [place, count] = [`${here}${type.name}`, 0];
      return draw(type(given), `${here}${type.name}`);
    }
    const at = shown.push({ tag: String(type), props: given, text: "" }) - 1;
    const ref = given.ref as { current: unknown } | undefined;
    if (ref && typeof ref === "object") ref.current = element(String(type));
    const text = draw(given.children, here);
    shown[at].text = text;
    return text;
  }

  async function settle() {
    for (let quiet = 0; quiet < 3; quiet++) {
      while (stale) {
        [stale, shown, written] = [false, [], []];
        Object.assign(globalThis, { testHooks: hooks });
        draw({ type: component, props }, "");
        const now = due;
        due = [];
        for (const key of now) start(key);
      }
      await new Promise((done) => setTimeout(done));
      if (stale) quiet = -1;
    }
  }

  await settle();
  return {
    went,
    text: () => written.join(" "),
    /** From now on nothing has a height, as when the style sheet hides it, or everything has. */
    async sized(height: number) {
      tall = height;
      stale = true;
      await settle();
    },
    /** The tag of the element that last got the keyboard. */
    focused: () => focused,
    /** They went to another page and came back: Next keeps the state, and starts every effect again. */
    async again() {
      for (const effect of effects.values()) effect.end?.();
      for (const effect of effects.values()) effect.end = undefined;
      for (const key of effects.keys()) start(key);
      await settle();
    },
    /** They went to another page, and this one is gone. */
    leave() {
      for (const effect of effects.values()) effect.end?.();
      effects.clear();
    },
    /** What has come in since. */
    settle,
    all: (tag: string) => shown.filter((one) => one.tag === tag),
    async submit() {
      const form = shown.find((one) => one.tag === "form");
      (form?.props.onSubmit as (event: object) => void)({ preventDefault: () => null });
      await settle();
    },
    async press(text: string) {
      const button = shown.find((one) => one.tag === "button" && one.text === text);
      if (!button) throw new Error(`no button "${text}"`);
      (button.props.onClick as () => void)();
      await settle();
    },
  };
}
