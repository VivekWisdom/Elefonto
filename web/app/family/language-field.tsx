import { ALL_LANGUAGES, htmlLang, type Language, nameInList } from "@/lib/languages";
import type { FamilyWords } from "@/lib/family/words";
import { field, hint, label } from "@/lib/ui";

/** The one language that somebody speaks, hears and reads in a family call. */
export function LanguageField({
  words: t,
  value,
  onChange,
  disabled,
}: {
  words: FamilyWords;
  /** Null until they say it. */
  value: Language | null;
  onChange: (language: Language) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-2">
        <span className={label}>{t.language}</span>
        <select
          required
          value={value ?? ""}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value as Language)}
          className={field}
        >
          {!value && (
            <option value="" disabled>
              {t.choose}
            </option>
          )}
          {ALL_LANGUAGES.map((one) => (
            <option key={one} value={one} lang={htmlLang(one)}>
              {nameInList(one)}
            </option>
          ))}
        </select>
      </label>
      <p className={hint}>{t.languageAbout}</p>
    </div>
  );
}
