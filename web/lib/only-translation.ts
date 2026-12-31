/**
 * Whether only the translation is to be heard in a call between two, and not the other one's own voice
 * beneath it. In doubt that voice, so that nobody sits in silence: without the AI's track for this side,
 * which the worker names (`worker/interpreter.py`), nothing is translated. The phone app uses it too.
 */
export function onlyTranslation(
  state: string | undefined,
  me: string,
  voices: Iterable<{ isAi: boolean; name: string }>,
) {
  return state === "translating" && [...voices].some(({ isAi, name }) => isAi && name === `for-${me}`);
}
