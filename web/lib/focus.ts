/**
 * As the `ref` of what replaces the thing that was just pressed, so that whoever uses a keyboard or a
 * screen reader goes on there. Runs once, when it appears. The elephant is open over a page, and that
 * must not move.
 */
export const goOnHere = (element: HTMLElement | null) =>
  element?.focus({ preventScroll: Boolean(element.closest?.(".elephant-panel")) });
