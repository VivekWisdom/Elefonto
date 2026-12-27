import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES } from "@/lib/languages";

/** A button with a globe that opens the list of all languages, each in its own letters. */
export function Languages({
  label,
  value,
  onChoose,
  className,
  children,
}: {
  label: string;
  value: Language | "";
  onChoose: (language: Language) => void;
  className: string;
  children: React.ReactNode;
}) {
  return (
    <label className={`${className} relative has-[:focus-visible]:outline-4 has-[:focus-visible]:outline-foreground`}>
      <svg viewBox="0 0 24 24" aria-hidden className="size-6 shrink-0 fill-none stroke-current stroke-2">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3Z" />
      </svg>
      {children}
      {/* The browser's own list, over the whole button. */}
      <select
        aria-label={label}
        value={value}
        onChange={(event) => onChoose(event.target.value as Language)}
        className="absolute inset-0 size-full cursor-pointer opacity-0"
      >
        {value === "" && <option value="" disabled hidden />}
        {ALL_LANGUAGES.map((language) => (
          <option key={language} value={language} lang={htmlLang(language)}>
            {LANGUAGES[language].own}
          </option>
        ))}
      </select>
    </label>
  );
}
