/**
 * Whether this browser holds a space that was closed without an account. Its key is in a cookie that
 * no script can read, so this only remembers until when it can be opened again.
 */
const KEY = "closed-space";

export function rememberClosed(ends: string) {
  try {
    localStorage.setItem(KEY, ends);
  } catch {
    // The browser keeps nothing for this site. Then the front page only offers a new space.
  }
}

export function forgetClosed() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // Nothing was kept.
  }
}

export function hasClosed(now = Date.now()) {
  try {
    return Date.parse(localStorage.getItem(KEY) ?? "") > now;
  } catch {
    return false;
  }
}
