import { type ConfigPlugin, withAndroidManifest } from "expo/config-plugins";

/**
 * Puts the parts of the long-call alert into the app's manifest. Without LONG_CALLS=1 when the app is
 * built, nothing is added: no permission, no service, and Android's settings don't name the app.
 *
 * They start switched off. The app switches them on once the person has asked for it on its own page,
 * and off again with the same switch (`allow` in Watch.kt).
 */
export const withLongCalls: ConfigPlugin = (config) =>
  withAndroidManifest(config, (made) => {
    const { manifest } = made.modResults;
    const app = manifest.application?.[0];
    if (!app) throw new Error("the manifest has no application");
    // Only whether a call goes on. Android gives a number with it only to apps with READ_CALL_LOG,
    // which this app never asks for.
    const uses = (manifest["uses-permission"] ??= []);
    if (!uses.some((one) => one.$["android:name"] === PERMISSION)) {
      uses.push({ $: { "android:name": PERMISSION } });
    }
    const parts = { service: SERVICES, receiver: RECEIVERS };
    for (const [kind, wanted] of Object.entries(parts) as [keyof typeof parts, Part[]][]) {
      const names = wanted.map((one) => one.$["android:name"]);
      const others = (app[kind] ?? []).filter((one) => !names.includes(one.$["android:name"]));
      app[kind] = [...others, ...wanted] as never;
    }
    return made;
  });

type Part = {
  $: { "android:name": string } & Record<string, string>;
  "intent-filter"?: { action: { $: { "android:name": string } }[] }[];
  "meta-data"?: { $: Record<string, string> }[];
};

const PERMISSION = "android.permission.READ_PHONE_STATE";
const name = (part: string) => `app.longcalls.${part}`;
const hears = (action: string) => [{ action: [{ $: { "android:name": action } }] }];
const off = { "android:enabled": "false" };
// Only Android itself has the permission that these ask for, so no other app can use them.
const forAndroid = (permission: string) => ({
  ...off,
  "android:exported": "true",
  "android:permission": `android.permission.${permission}`,
});

const SERVICES: Part[] = [
  {
    $: { "android:name": name("CallScreen"), ...forAndroid("BIND_SCREENING_SERVICE") },
    "intent-filter": hears("android.telecom.CallScreeningService"),
  },
  {
    $: { "android:name": name("WhatsAppCalls"), ...forAndroid("BIND_NOTIFICATION_LISTENER_SERVICE") },
    "intent-filter": hears("android.service.notification.NotificationListenerService"),
    // From Android 12 on we aren't even given what belongs to a chat.
    "meta-data": [
      {
        $: {
          "android:name": "android.service.notification.disabled_filter_types",
          "android:value": "conversations",
        },
      },
    ],
  },
];

const RECEIVERS: Part[] = [
  {
    // Sent by the phone's own system, which can run apart from Android's. Nobody else may send it.
    $: { "android:name": name("PhoneStates"), ...off, "android:exported": "true" },
    "intent-filter": hears("android.intent.action.PHONE_STATE"),
  },
  { $: { "android:name": name("LookAgain"), "android:exported": "false" } },
  { $: { "android:name": name("FineButton"), "android:exported": "false" } },
];
