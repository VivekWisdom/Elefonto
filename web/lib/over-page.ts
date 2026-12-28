/** On what has to stay above everything else on a page: an incoming call, and 112. */
export const ON_TOP = { "data-on-top": "" };

/** The browser puts a popover above all of the page, so it goes when one of those comes. */
export function closeOver() {
  // Older browsers don't have it. There nothing lies over the page either.
  for (const box of document.querySelectorAll<HTMLElement>("[popover]")) box.hidePopover?.();
}

/** Not in a browser without popovers, and never above a call or 112. */
export const canLieOver = () =>
  "popover" in HTMLElement.prototype && !document.querySelector("[data-on-top]");
