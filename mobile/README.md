# The phone app

It has two ways in, chosen on the first screen:

- **Use the app:** the website's own screens in a web view, for someone with an account. The app adds what a website can't do: ringing, picking a contact, sharing, and signing in with Google.
- **I have an invite code:** for a relative without an account, who is only rung. Their phone rings like for any other call, and they talk in the app.

Android and iPhone share this code (Expo and React Native). The name of the app comes from `../app.config.json`.

**On 26 December 2026 it rang a Pixel 9a, and both sides heard each other.** It has never run on an iPhone. See [What is not proven](#what-is-not-proven).

## Try it without a server

```sh
pnpm install
pnpm mock      # then w for a browser. Expo Go should work too, but is untried
```

Mock mode pretends everything: no server, no push, no sound, no microphone, and no website. Open `/app?code=ta` for Tamil, `ta-young` for someone under 18, `old` for a used link. After "I agree", the home screen has a button for each kind of call. "Use the app" shows a stand-in for the website, which can ring as another account or for help.

## The website inside the app

`src/logic/bridge.ts` holds what the app and the page may say to each other; the website's half is `web/lib/phone-app.ts`. `src/logic/web-app.ts` acts on it.

- Only the site in `extra.site` is shown. Other addresses open in the phone's browser, phone or messages. Messages from another origin, and unknown or malformed ones, are dropped.
- **Signing in:** Google refuses its page inside an app. The web view's WebCrypto makes a random `verifier`, the phone's browser opens `/api/sign-in?app=<SHA-256 of it>`, and comes back to `<scheme>://signed-in?code=`. The verifier is in the Keychain or Keystore, and is used once. The app has no hashing or random numbers of its own.
- Rings say who is calling: `kind` is `call` (the AI's, for a paired phone), `direct` or `help` (for a signed-in account, answered through `/api/direct`). While one of the last two rings, the app asks every 3 seconds whether it still does.
- **Contacts:** the page asks for the list (`list-contacts`), and the user ticks people in it. Android asks for `READ_CONTACTS` when the button is first pressed. Names and one number each go to the page on this phone, and only the names of those who are ticked go to our server. An older website still gets the picker for one person (`pick-contacts`). Writing contacts is blocked.
- **Invitations between accounts:** a link to `/connect` opens in the app, which shows that page with the code behind the "#". `<scheme>://connect?invite=` does the same, for the page's own button.

## Checks

```sh
pnpm lint      # ESLint and types
pnpm test      # on a Mac also compiles and runs the iPhone's rule for pushes
pnpm run doctor
pnpm bundle    # JavaScript for both phones
```

## Build it for a phone

CallKit and Telecom are native code, so real calls need a build of our own, not Expo Go.

| Needed | iPhone | Android |
|---|---|---|
| Tools | A Mac with Xcode and CocoaPods | Android Studio with its SDK |
| Account | Apple Developer Program, paid: VoIP pushes need it | A Firebase project, free |
| For the app | An app ID with Push Notifications and Associated Domains | `google-services.json` in this folder (git ignores it) |
| For the server | An APNs key, its ID, the team ID and the app ID | A Firebase service account |
| For links to open the app | `/.well-known/apple-app-site-association` on the site, with the team ID | `/.well-known/assetlinks.json`, with the fingerprint of the signing key |
| Command | `npx expo run:ios --device` | `npx expo run:android --device` |

Or let Expo's servers build it for Android, with nothing to install here: `npx eas-cli build --platform android --profile phone`. It gives a link to open on the phone. Once per project, `google-services.json` goes there as a private file: `npx eas-cli env:set --environment preview --name GOOGLE_SERVICES_JSON --type file --visibility secret --value ./google-services.json`.

For the test site there is `--profile phone-test`. It has the same app ID, so on a phone it takes the place of the usual app, which has to be installed again afterwards with a higher `versionCode`.

Both read these when the app is built:

- `APP_ID`: the app ID in both stores. It can't change after the first upload.
- `EXPO_PUBLIC_SITE`: the address of the site, if not the usual one.

VoIP pushes don't reach the iPhone simulator. Until the two site files exist, the link can be pasted into the app.

## How a call goes

1. The server pushes `type: "ring"`. Native code checks it (`RingPush`, in the patch) before anything rings: any other push, or one that has expired, is dropped.
2. The phone shows its own call screen. `src/logic/calls.ts` runs the call from there, and `src/logic/call.ts` decides what our screen says.
3. Only after "Answer" does the app ask the server for the room and open the microphone.

- An iPhone insists that every VoIP push shows a call. An expired one is reported and ended at once, so it may flash. The server should let pushes expire with the ring (`apns-expiration`, and `ttl` with high priority for Firebase).
- A phone whose clock is far ahead treats every ring as expired.
- The device token is in the Keychain or Keystore, on this phone only. Nothing is logged, recorded or measured.
- The words of the call screen are the website's (`web/lib/to-them.ts`). The rest are in `src/words.ts`.

## The patched call module

`patches/` changes `expo-callkit-telecom` 1.0.1 in two ways:

- **Answer on Android when the push started the app** ([issue 67](https://github.com/mfairley/expo-callkit-telecom/issues/67)): the code of the unmerged pull request 68. Drop it once a release has it.
- **Our push**: the module expects its own format. `RingPush.swift` and `RingPush.kt` read ours.

`@livekit/react-native` stays at exactly 3.1.1 and its WebRTC at 150.1.1. WebRTC 150.2.0 renamed a class that the call module uses, so an iPhone build would not link ([issue 72](https://github.com/mfairley/expo-callkit-telecom/issues/72)). Raise them together, once that is fixed.

If the module doesn't work out, `react-native-callkeep` with `react-native-voip-push-notification` can take its place in `src/services/system-phone.ts` and the push token part of `real.ts`.

## The sound of a call

A call that rings is Android's own (Core-Telecom): it is heard at the ear, and the volume buttons change it. Google's library says that Android sometimes jumps to the loudspeaker as a call begins, so `logic/calls.ts` puts that back once, unless they pressed Speaker.

A call on the website's own pages runs in the web view, which takes the loudspeaker by itself. `web/lib/call-sound.ts` chooses the speaker at the ear, and tells the app where the call is heard (`call`). `modules/in-call` then darkens the screen at the ear and gives the volume buttons to the call. Read in Chromium's source, and tested with a made-up web view only: **it still has to be heard on a real phone**, with and without headphones.

## The alert about long calls

`modules/long-calls` is a native module of our own, for Android 10 and later. It is part of an app only if `LONG_CALLS=1` was set when it was built (`plugin.ts`): `npx eas-cli build --platform android --profile phone-long-calls`. Otherwise the app asks Android for nothing new. The website needs `LONG_CALLS=1` too, or no screen speaks of it.

| Part | What Android gives it | What they have to allow |
|---|---|---|
| `CallScreen` (`CallScreeningService`) | The number of a call that isn't in the contacts, just before it rings or, as documented, is dialled. Every call is let through | The role "caller ID and spam app". Only one app can have it, so Truecaller loses it |
| `PhoneStates` | That a call was taken, and that the phone is free again. No number | "Phone" (`READ_PHONE_STATE`) |
| `WhatsAppCalls` (`NotificationListenerService`) | All notices. Only those of WhatsApp are looked at, only calls, and only the title: is it a bare number, or a name with "~"? | Notification access |
| `LookAgain` | The time for the next look | Nothing |

- `Rule.kt` decides, without anything of Android. `Server.kt` is the only code that sends something: an ID that the phone made up, the minutes, and whether it is over. The number is compared with the contacts and then forgotten. It is never written down, not even on the phone.
- In doubt nobody is told: contacts that can't be read, an end that nobody saw, or a second call during another one, because Android doesn't say which of the two they go on with.
- **The app may be closed.** Android starts it for a call, for the phone state and for the alarm. With notification access Android keeps it running, and the alert comes on the minute. With only ordinary calls allowed it depends on an alarm that may come some minutes late.
- **Some makers close apps for good** (Xiaomi, Oppo, Vivo, Realme and OnePlus are known for it, Samsung puts them to sleep). Then nothing is noticed until the app is opened again, and nobody hears of that. So the page says that no alert doesn't mean that all is well, and asks for "Unrestricted" under battery.
- On a mobile network without internet during calls (2G, some 3G), the alert goes out only once the call is over, and says so.
- Android 13 and later block notification access for an app that didn't come from a store, until "Allow restricted settings" is pressed in the app's settings.
- Google Play: none of its restricted permissions (`READ_CALL_LOG`, exact alarms, accessibility) is used. It still wants to be told why an app reads notifications, and its review can say no.
- An iPhone can't do any of this.

`gradle -p modules/long-calls/check test` compiles the Kotlin against the real classes of Android 15 and plays made-up calls through them, without a phone or the Android SDK. Only `LongCallsModule.kt` is compiled against a stand-in for Expo.

### To try on real phones

Two Android phones with two connected accounts: the parent's with this build, the family's with any version. Before testing, 20 minutes can be made 2 in a build of your own: `FIRST` in `Rule.kt` and `core/long_call.py`.

1. The build compiles. Settings has "Long calls with someone you haven't saved". Switch it on, and allow each of the four.
2. A call **from** a number that isn't saved, for more than 20 minutes: the parent sees the notice, the family gets the line. Then the same with a saved number: nothing.
3. A call **to** a number that isn't saved. Android's documentation says that we are asked about those too.
4. A WhatsApp call, voice and video, from a number that isn't saved, then from one that is. If nothing comes, the title of its notice isn't what we expect (`Title` in `Rule.kt`).
5. During 2 and 4, press Call on the family's phone: does the parent's phone ring, and what happens to the first call when they answer?
6. "I'm fine" on the notice, with the app closed: the family hears of it once.
7. All of it with the app swiped away, after an hour with a dark screen, after a restart, and on a Xiaomi, Oppo or Vivo phone.
8. With Truecaller on the phone: what is lost, and does it say so?
9. Internet off during the call, and on again afterwards.
10. Switch it off: Android's settings no longer list the app for notifications.

## What is not proven

Checked without a phone: the logic by tests, both bundles, `expo prebuild` (permissions, background modes, texts), the mock screens in a browser, and both `RingPush` files compiled and run alone.

On Android it has been built, and one call worked. The rest of these are open:

- That the pinned versions link on an iPhone, and that the whole patch compiles on both.
- That a push rings a phone that has been asleep for long, or has the app closed. On Android it rang while locked.
- That Answer then connects. On a locked Android phone the app may start only after unlocking, so it has 60 seconds.
- Sound: CallKit and LiveKit share it (`real.ts` starts LiveKit's sound only when CallKit says so). Also speaker, Bluetooth, mute from the phone's own screen, and the quieter voice under a translation.
- "Talk again", which starts as an outgoing call, and calling 112 straight after hanging up.
- Links opening the app, TalkBack and VoiceOver, and very large system text.
- Anything against the real server.
- The texts in the ten Indian languages, by someone who speaks them.

### To try on a real phone, for "Use the app"

It needs version 0.2.0 or later: `react-native-webview`, `expo-contacts` and the ring's `kind` are native code. The user tried the app on an Android phone on 26 and 27 December; which of these steps that covered is not written down. The version line in Settings needs 0.4.0, built on 27 December and not yet run on a phone.

1. The Android build compiles, with the changed `RingPush.kt`. (Done on 26 December.)
2. "Use the app" shows the site. Close and reopen: still the same space, still signed in.
3. Google sign-in opens the browser and comes back to the app, also after closing the app while the browser is open.
4. A call from `/ring` inside the app: the microphone is asked for, and both sides hear.
5. A ring from another account and a ring for help, with the app open, closed and locked. Decline from the notification with the app closed (the server is then not told, and gives up after 30 seconds).
6. Back button, the offline screen and "Try again", the keyboard over a field, the camera and photo library for a letter, "Share", the calendar file download, a WhatsApp link, `tel:112`.
7. Picking a contact: allowed, refused, several numbers.
8. A native ring while a call is going on inside the web view.
9. On an iPhone: all of it, and there is no way back from the website to the first screen.
10. A practice call with "Play both sides yourself": "Open their side" opens the phone's browser, and the call can be answered there. Copy that address into another browser: it must say that this is a practice call, and offer the made-up one.
