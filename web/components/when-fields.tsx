"use client";

import type { Repeat } from "@/lib/calendar";
import { dateIn, laterDate, ownZone } from "@/lib/times";
import { chip, field, hint, label } from "@/lib/ui";
import { useWords } from "./screens";

const LAST_DAY = 366; // as in core/reminders.py
const OFTEN: (Repeat | null)[] = [null, "daily", "weekly"];

export type When = { day: string; time: string; repeat: Repeat | null };

type Props = {
  when: When;
  onChange: (when: When) => void;
  /** Said below a field that is still empty. */
  missing: boolean;
  /** Something calls at that time, so there has to be one. */
  needsTime?: boolean;
  dayField?: React.Ref<HTMLInputElement>;
  timeField?: React.Ref<HTMLInputElement>;
  dayClass?: string;
};

/** The day, the time and how often: on the user's own clock. */
export function WhenFields({ when, onChange, missing, needsTime, dayField, timeField, dayClass }: Props) {
  const words = useWords();
  const t = words.calendar;
  const today = dateIn(ownZone());
  return (
    <>
      <label className="flex flex-col gap-2">
        <span className={label}>{t.day}</span>
        <input
          ref={dayField}
          type="date"
          className={dayClass ?? field}
          value={when.day}
          min={today}
          max={laterDate(today, LAST_DAY)}
          onChange={(event) => onChange({ ...when, day: event.target.value })}
        />
        {missing && !when.day && <span className="text-lg text-danger">{t.chooseDay}</span>}
      </label>
      <label className="flex flex-col gap-2">
        <span className={label}>{t.time}</span>
        <input
          ref={timeField}
          type="time"
          className={field}
          value={when.time}
          onChange={(event) => onChange({ ...when, time: event.target.value })}
        />
        {!needsTime && <span className={hint}>{t.anyTime}</span>}
        {needsTime && missing && !when.time && (
          <span className="text-lg text-danger">{words.timed.chooseTime}</span>
        )}
      </label>
      <fieldset>
        <legend className={`${label} mb-3`}>{t.repeat}</legend>
        <div className="flex flex-wrap gap-2">
          {OFTEN.map((often) => (
            <label key={often ?? "once"} className={chip}>
              <input
                type="radio"
                name="repeat"
                className="sr-only"
                checked={often === when.repeat}
                onChange={() => onChange({ ...when, repeat: often })}
              />
              {often === null ? t.once : often === "daily" ? words.times.everyDay : t.weekly}
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}
