/**
 * Saves one value at a time, and of those that came in meanwhile only the last: two requests on
 * their way at once can arrive in the other order. Ends once nothing is left, and fails only if the
 * last value did.
 */
export function lastWins<T>(save: (value: T) => Promise<unknown>) {
  let waiting: { value: T } | null = null;
  let running: Promise<void> | null = null;

  async function run() {
    try {
      while (waiting) {
        const { value } = waiting;
        waiting = null;
        try {
          await save(value);
        } catch (reason) {
          if (!waiting) throw reason;
        }
      }
    } finally {
      running = null;
    }
  }

  return (value: T) => {
    waiting = { value };
    return (running ??= run());
  };
}
