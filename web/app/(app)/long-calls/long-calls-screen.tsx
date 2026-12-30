"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Back } from "@/components/back";
import { boxed, Column, Columns, sheet } from "@/components/columns";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { api, useLoad } from "@/lib/api";
import { type Mine, type MyAlert, type OneOfThem, PATH, saysOnPhone, works } from "@/lib/long-calls";
import { type Allowed, tellApp, watchAllowed } from "@/lib/phone-app";
import { chip, heading, hint, primary, secondary, title } from "@/lib/ui";

const REFRESH_MS = 30_000;
const STARTS_WITHIN_MS = 5000;

/**
 * Where someone switches the alert on for their own phone. All of it is explained before Android asks
 * anything. An alert that goes on now comes first, because the phone's notice opens this page.
 */
export function LongCallsScreen() {
  const words = useWords();
  const t = words.longCalls;
  const { data, failed, reload } = useLoad<Mine>(PATH);
  const [phone, setPhone] = useState<Allowed | null>(null);

  useEffect(() => watchAllowed(setPhone), []);
  useEffect(() => {
    const timer = setInterval(reload, REFRESH_MS);
    return () => clearInterval(timer);
  }, [reload]);

  if (!data || !phone) {
    return failed && !data ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  }
  // Also off: when nobody chosen is connected any more, and when the app was installed again or another
  // account was here, so that this phone knows nothing of it.
  const told = data.people.some((one) => one.told);
  const on = data.on && told && (!phone.there || phone.on === true);
  const now = data.alerts.filter(({ state }) => state === "on" || state === "unknown");
  const before = data.alerts.filter((one) => !now.includes(one));

  return (
    <Columns className="wide:grid-rows-[auto_auto_1fr] wide:gap-y-6">
      <div className="flex flex-col gap-4 wide:col-span-2">
        <Back to="/settings">{words.nav.settings}</Back>
        <h1 className={title}>{t.title}</h1>
      </div>

      <Column className="wide:col-start-1">
        {now.map((alert) => (
          <Alert key={alert.id} alert={alert} onChange={reload} />
        ))}
        <p className="text-xl">{t.why}</p>
      </Column>

      {/* Before the switch, also on a phone. */}
      <Column className={`${sheet} wide:col-start-2 wide:row-span-2 wide:row-start-2`}>
        <dl className="flex flex-col gap-4">
          <About name={t.learnTitle}>{t.learn}</About>
          <About name={t.neverTitle}>{t.never}</About>
        </dl>
        <p className="text-lg">{t.yours}</p>
        <p className="text-lg">{t.misses}</p>
      </Column>

      <Column className="wide:col-start-1">
        {data.paused && (
          <p role="status" className="border-l-4 border-danger pl-4 text-xl font-semibold">
            {t.paused}
          </p>
        )}
        {(on || !data.paused) && (
          <Who
            key={on ? "on" : "off"}
            people={data.people}
            on={on}
            there={phone.there}
            onChange={reload}
          />
        )}
        {on && (
          <section className="flex flex-col gap-5">
            {!data.paused && (
              <p role="status" className="text-xl font-semibold">
                {!phone.there || works(phone) ? t.isOn : t.waits}
              </p>
            )}
            {phone.there && <Allow phone={phone} />}
            <SwitchOff onChange={reload} />
          </section>
        )}
        {before.length > 0 && (
          <section className="flex flex-col gap-3">
            <h2 className={heading}>{t.today}</h2>
            {before.map((alert) => (
              <Alert key={alert.id} alert={alert} onChange={reload} />
            ))}
          </section>
        )}
      </Column>
    </Columns>
  );
}

function About({ name, children }: { name: string; children: string }) {
  return (
    <div>
      <dt className="text-xl font-semibold">{name}</dt>
      <dd className="text-lg">{children}</dd>
    </div>
  );
}

/** The same words as on the phone's notice, for as long as our server has it. */
function Alert({ alert, onChange }: { alert: MyAlert; onChange: () => void }) {
  const words = useWords();
  const t = words.longCalls;
  const [state, setState] = useState<"" | "busy" | "failed">("");
  const goesOn = alert.state === "on" || alert.state === "unknown";

  async function fine() {
    setState("busy");
    try {
      await api(`${PATH}/${alert.id}/fine`, { method: "POST" });
      setState("");
      onChange();
    } catch {
      setState("failed");
    }
  }

  return (
    <section
      className={`flex flex-col gap-3 rounded-2xl border-2 px-5 py-4 ${goesOn ? "border-accent" : "border-foreground/20"} wide:bg-white`}
    >
      <p className="text-lg font-semibold tabular-nums">
        {alert.at && new Date(alert.at).toLocaleTimeString(words.locale, { timeStyle: "short" })} ·{" "}
        {t.lasted(alert.minutes)}
      </p>
      <p className="text-xl">{alert.state === "fine" ? t.saidFine : (goesOn ? t.alert : t.toldOf)(alert.told.join(", "))}</p>
      {goesOn && (
        <button type="button" disabled={state === "busy"} onClick={fine} className={primary}>
          {t.fine}
        </button>
      )}
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {t.failed}
        </p>
      )}
    </section>
  );
}

type WhoProps = { people: OneOfThem[]; on: boolean; there: boolean; onChange: () => void };

/** Their choice, which also switches it on. Nobody is chosen for them. */
function Who({ people, on, there, onChange }: WhoProps) {
  const words = useWords();
  const t = words.longCalls;
  const [chosen, setChosen] = useState(() => people.filter(({ told }) => told).map(({ id }) => id));
  const [state, setState] = useState<"" | "busy" | "saved" | "failed">("");
  const same = people.every(({ id, told }) => chosen.includes(id) === told);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setState("busy");
    try {
      if (on) {
        await api(`${PATH}/people`, { method: "PUT", json: { people: chosen } });
      } else {
        const { key } = await api<{ key: string }>(PATH, { method: "PUT", json: { people: chosen } });
        if (!(await startsOnPhone(key, saysOnPhone(words)))) {
          await api(PATH, { method: "DELETE" });
          throw new Error("this phone didn't start");
        }
      }
      setState("saved");
      onChange();
    } catch {
      setState("failed");
    }
  }

  if (!people.length) {
    return (
      <section className="flex flex-col gap-3">
        <p className="text-xl">{t.nobody}</p>
        <Link href="/people" className={secondary}>
          {words.nav.people}
        </Link>
      </section>
    );
  }
  return (
    <form onSubmit={save} className="flex flex-col gap-4">
      <fieldset className="flex flex-wrap gap-3" disabled={state === "busy"}>
        <legend className={`${heading} mb-3`}>{t.who}</legend>
        {people.map(({ id, name }) => (
          <label key={id} className={`${chip} wrap-anywhere`}>
            <input
              type="checkbox"
              className="sr-only"
              checked={chosen.includes(id)}
              onChange={({ target }) => {
                setChosen((now) => (target.checked ? [...now, id] : now.filter((one) => one !== id)));
                setState("");
              }}
            />
            {name}
          </label>
        ))}
      </fieldset>
      {!on && !there && <p className="text-xl">{t.onlyPhone}</p>}
      {(on ? !same : there) && (
        <button type="submit" disabled={state === "busy" || !chosen.length} className={primary}>
          {on ? words.save : t.switchOn}
        </button>
      )}
      <p role="status" className="text-lg font-semibold empty:hidden">
        {on && state === "saved" && words.account.saved}
      </p>
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </form>
  );
}

/** Whether this phone watches now. */
function startsOnPhone(key: string, says: Record<string, string>) {
  return new Promise<boolean>((resolve) => {
    const done = (yes: boolean) => {
      clearTimeout(timer);
      stop();
      resolve(yes);
    };
    // The answer to the look comes first, and says nothing about the start yet.
    const timer = setTimeout(() => done(false), STARTS_WITHIN_MS);
    const stop = watchAllowed((allowed) => allowed.on && done(true), STARTS_WITHIN_MS);
    tellApp({ type: "watch-calls", key, says });
  });
}

/** Each of Android's own questions, with what it means before it is asked. */
function Allow({ phone }: { phone: Allowed }) {
  const words = useWords();
  const t = words.longCalls;
  const ask = (what: "calls" | "whatsapp" | "notices" | "settings") =>
    tellApp({ type: "long-calls", ask: what });
  return (
    <>
      <One name={words.notify.title} how={t.noticesHow} yes={phone.notices} onAllow={() => ask("notices")} />
      <One name={t.calls} how={t.callsHow} yes={phone.calls} onAllow={() => ask("calls")} />
      <One name={t.whatsapp} how={t.whatsappHow} yes={phone.whatsapp} onAllow={() => ask("whatsapp")}>
        <p className={hint}>{t.blocked}</p>
      </One>
      <One name={t.battery} how={t.batteryHow} yes={phone.runs} />
      <button type="button" onClick={() => ask("settings")} className={secondary}>
        {t.appSettings}
      </button>
    </>
  );
}

type OneProps = {
  name: string;
  how: string;
  yes?: boolean;
  onAllow?: () => void;
  children?: React.ReactNode;
};

function One({ name, how, yes, onAllow, children }: OneProps) {
  const t = useWords().longCalls;
  return (
    <section className={`flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}>
      <h2 className="flex flex-wrap items-baseline justify-between gap-x-4 text-xl font-semibold">
        {name}
        {yes && <span className="text-lg text-accent">✓ {t.allowed}</span>}
      </h2>
      {!yes && <p className="text-lg">{how}</p>}
      {!yes && children}
      {!yes && onAllow && (
        <button type="button" onClick={onAllow} className={secondary}>
          {t.allow}
          <span className="sr-only">: {name}</span>
        </button>
      )}
    </section>
  );
}

function SwitchOff({ onChange }: { onChange: () => void }) {
  const words = useWords();
  const [failed, setFailed] = useState(false);

  async function off() {
    setFailed(false);
    // This phone first: it stops even if our server can't be reached.
    tellApp({ type: "long-calls", ask: "stop" });
    try {
      await api(PATH, { method: "DELETE" });
      onChange();
    } catch {
      setFailed(true);
    }
  }

  return (
    <>
      <button type="button" onClick={off} className={secondary}>
        {words.longCalls.switchOff}
      </button>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </>
  );
}
