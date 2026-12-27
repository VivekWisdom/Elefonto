import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

/**
 * Runs a component in Node: its own code, hooks and buttons, without a browser. It knows only the
 * hooks that the week's page uses, and any other one is an error here.
 */

const root = new URL("../../", import.meta.url);
const fake = (code: string) => `data:text/javascript,${encodeURIComponent(code)}`;
const instead: Record<string, string> = {
  react: fake(`const at = () => globalThis.testHooks;
    export const useState = (first) => at().useState(first);
    export const useEffect = (run, on) => at().useEffect(run, on);
    export const useCallback = (made) => made;
    export const useRef = (first) => at().useState(() => ({ current: first }))[0];
    export const Fragment = (props) => props.children;
    export const createContext = () => null;
    const missing = () => { throw new Error("lib/testing/screen.ts has no such hook yet"); };
    export { missing as useContext, missing as useSyncExternalStore, missing as useMemo };`),
  "next/navigation": fake("export const useRouter = () => globalThis.testHooks.router;"),
  "next/link": fake("export default (props) => ({ type: 'a', props });"),
  // The real one follows a language that is kept in the browser.
  "@/components/screens": fake(`export const useWords = () => globalThis.testHooks.words;
    export const Small = () => null;`),
  // Only for someone without a space, and it brings half the app with it.
  "./welcome": fake("export const Welcome = () => null;"),
};
instead["./screens"] = instead["@/components/screens"];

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

type Props = Record<string, unknown> & { children?: unknown };
type Element = { type: unknown; props: Props; key?: string | null };
export type Shown = { tag: string; props: Props; text: string };

export async function screen(component: unknown, props: Props, words: unknown) {
  const state = new Map<string, unknown>();
  const effects = new Map<string, unknown[]>();
  const went: string[] = [];
  let place = "";
  let count = 0;
  let stale = true;
  let due: (() => void)[] = [];
  let shown: Shown[] = [];
  let written: string[] = []; // what is on the screen as text, in order

  const hooks = {
    words,
    router: { push: (path: string) => went.push(path), replace: (path: string) => went.push(path) },
    useState(first: unknown) {
      const key = `${place}#${count++}`;
      if (!state.has(key)) state.set(key, typeof first === "function" ? first() : first);
      const set = (to: unknown) => {
        state.set(key, typeof to === "function" ? to(state.get(key)) : to);
        stale = true;
      };
      return [state.get(key), set];
    },
    useEffect(run: () => void, on: unknown[]) {
      const key = `${place}#${count++}`;
      const before = effects.get(key);
      if (before && before.every((one, at) => Object.is(one, on[at]))) return;
      effects.set(key, on);
      due.push(run);
    },
  };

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
        for (const run of now) run();
      }
      await new Promise((done) => setTimeout(done));
      if (stale) quiet = -1;
    }
  }

  await settle();
  return {
    went,
    text: () => written.join(" "),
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
