import { AudioDeviceModule, AudioEngineAvailability, registerGlobals } from "@livekit/react-native";
import { permissions } from "@livekit/react-native-webrtc";
import Constants from "expo-constants";
import * as Contacts from "expo-contacts/legacy";
import * as system from "expo-callkit-telecom";
import * as Notifications from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { LogLevel, setLogLevel } from "livekit-client";
import { PermissionsAndroid, Platform } from "react-native";
import { longCalls as native } from "../../modules/long-calls";
import { serverAt } from "../logic/api";
import { chosen, everyone } from "../logic/contacts";
import { pageBehind } from "../logic/links";
import type { LongCalls } from "../logic/long-calls";
import { joinRoom } from "./room";
import type { Services } from "./types";
import { callAt, systemPhone } from "./system-phone";

// CallKit decides when there is sound. LiveKit must neither set up the sound itself nor start it
// before that: github.com/livekit/client-sdk-swift#integration-with-callkit
registerGlobals({ autoConfigureAudioSession: false });
setLogLevel(LogLevel.silent);
if (Platform.OS === "ios") {
  const sound = (on: boolean) =>
    void AudioDeviceModule.setEngineAvailability(
      on ? AudioEngineAvailability.default : AudioEngineAvailability.none,
    ).catch(() => null);
  sound(false);
  system.addAudioSessionActivatedListener(() => sound(true));
  system.addAudioSessionDeactivatedListener(() => sound(false));
}

const NOTIFY = PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS;
const mustAskToNotify = Platform.OS === "android" && Platform.Version >= 33;

const PUSH_TOKEN_MS = 10_000;

function onPushToken(watcher: (token: string) => void) {
  const listening = system.addVoIPPushTokenUpdatedListener(({ token }) => {
    if (token) watcher(token);
  });
  return () => listening.remove();
}

function pushToken() {
  return new Promise<string | null>((resolve) => {
    const stop = onPushToken((token) => done(token));
    const timer = setTimeout(() => done(null), PUSH_TOKEN_MS);
    function done(token: string | null) {
      clearTimeout(timer);
      stop();
      resolve(token);
    }
    system.registerVoIPPush();
    const known = system.getVoIPPushToken();
    if (known) done(known.token);
  });
}

/** Android shows these lines by itself. Only a press on one reaches us. */
function onPressedLine(watcher: (page: string) => void) {
  if (Platform.OS !== "android") return () => undefined;
  const heard = (pressed: Notifications.NotificationResponse | null) => {
    if (!pressed) return;
    Notifications.clearLastNotificationResponse(); // once is enough
    const page = pageBehind(pressed.notification.request.content.data);
    if (page) watcher(page);
  };
  const listening = Notifications.addNotificationResponseReceivedListener(heard);
  heard(Notifications.getLastNotificationResponse()); // the press that started the app
  return () => listening.remove();
}

const KEY = "paired";
const LOCKED_TOO: SecureStore.SecureStoreOptions = {
  // A call can be answered on a locked phone. Never copied to another one.
  keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
};

/** One value in the Keychain or Keystore. Null takes it away. */
function kept<T>(key: string) {
  return {
    read: async (): Promise<T | null> =>
      JSON.parse((await SecureStore.getItemAsync(key, LOCKED_TOO)) ?? "null"),
    write: (value: T | null) =>
      value === null
        ? SecureStore.deleteItemAsync(key, LOCKED_TOO)
        : SecureStore.setItemAsync(key, JSON.stringify(value), LOCKED_TOO),
  };
}

/** Android needs a yes before it hands over even the picked person's number. An iPhone doesn't. */
async function pickContacts() {
  if (Platform.OS === "android") {
    const { granted } = await Contacts.requestPermissionsAsync();
    if (!granted) return [];
  }
  return chosen(await Contacts.presentContactPickerAsync());
}

async function listContacts() {
  const { granted } = await Contacts.requestPermissionsAsync();
  if (!granted) return { allowed: false, people: [] };
  const { PhoneNumbers, Name } = Contacts.Fields;
  const { data } = await Contacts.getContactsAsync({ fields: [Name, PhoneNumbers] });
  return { allowed: true, people: everyone(data) };
}

const site: string = Constants.expoConfig?.extra?.site;
const scheme = [Constants.expoConfig?.scheme ?? ""].flat()[0];

const longCalls: LongCalls = {
  look: async () => (native ? native.look() : { there: false }),
  // The notices open the app by its own link.
  start: async (key, says) => native?.start(site, key, { ...says, opens: `${scheme}://long-calls` }),
  stop: async () => native?.stop(),
  allow: async (what) => {
    if (what === "whatsapp") return native?.allowWhatsApp();
    if (what === "settings") return native?.openAppSettings();
    const { READ_PHONE_STATE } = PermissionsAndroid.PERMISSIONS;
    const wanted = what === "calls" ? READ_PHONE_STATE : mustAskToNotify ? NOTIFY : null;
    const said = wanted ? await PermissionsAndroid.request(wanted) : "never_ask_again";
    // After two times no, Android doesn't ask again: then it is in the settings of the app.
    if (said === "never_ask_again") return native?.openAppSettings();
    if (what === "calls" && said === "granted") await native?.allowCalls();
  },
};

export const real: Services = {
  platform: Platform.OS === "ios" ? "ios" : "android",
  site,
  scheme,
  server: serverAt(site),
  pickContacts,
  listContacts,
  account: kept("account"),
  verifier: kept("verifier"),
  phone: systemPhone,
  join: joinRoom,
  askToRing: async () => {
    await permissions.request({ name: "microphone" }).catch(() => null);
    if (mustAskToNotify) await PermissionsAndroid.request(NOTIFY).catch(() => null);
  },
  canRing: async () => {
    const microphone = await permissions.query({ name: "microphone" });
    if (microphone !== "granted") return false;
    return !mustAskToNotify || PermissionsAndroid.check(NOTIFY);
  },
  pushToken,
  onPushToken,
  onPressedLine,
  callAt,
  longCalls,
  saved: kept(KEY),
};
