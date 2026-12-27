/**
 * Keeps the one button that matters in view, whatever the length of the page. It rests where it
 * stands in the page once that part is reached. Never around a button that agrees to something: what
 * they agree to has to pass by first.
 */
export function Foot({ aboveTabs, children }: { aboveTabs?: boolean; children: React.ReactNode }) {
  return (
    <div
      data-foot={aboveTabs ? "tabs" : ""}
      className={`sticky z-10 -my-3 bg-background py-3 ${aboveTabs ? "bottom-16" : "bottom-0"}`}
    >
      {children}
    </div>
  );
}
