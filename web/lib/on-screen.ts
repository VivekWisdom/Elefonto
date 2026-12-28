/**
 * Tells `changed` whether an element is on the screen. It has to be more than a pixel inside: the
 * first part of the landing page ends exactly where the window does, and what only touches the edge
 * would count too. Returns what ends the watch.
 */
export function watchScreen(element: Element, changed: (on: boolean) => void) {
  const observer = new IntersectionObserver((news) => changed(news[news.length - 1].isIntersecting), {
    rootMargin: "-1px",
  });
  observer.observe(element);
  return () => observer.disconnect();
}

/**
 * As the `ref` of something that the style sheet moves for ever: it stands still while it can't be
 * seen. For a part of a drawing the whole drawing counts.
 */
export function pauseOffScreen(element: HTMLElement | SVGElement | null) {
  if (!element) return;
  const whole = (element as Partial<SVGElement>).ownerSVGElement ?? element;
  return watchScreen(whole, (on) => {
    element.style.animationPlayState = on ? "" : "paused";
  });
}
