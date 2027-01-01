# Ringing them on WhatsApp

Written on 30 December 2026. **Built, off, and never tried with the real WhatsApp.** LiveKit's connector runs only in LiveKit's cloud, and Meta's side only with a business account. So the tests use stand-ins for both. What they show is that our side does the right thing with messages of the form described below, not that Meta sends exactly this form.

"Read" means read in search results that day: neither Meta's nor LiveKit's pages could be opened from where this was written. Nothing here is legal advice.

## What happens

1. Their yes to calls on their phone is saved, and their number is kept (as for every call to a phone).
2. You press **Ask on WhatsApp**. WhatsApp shows them our approved message, with buttons to allow calls or not.
3. They allow it, for a time or for ever. Only then can you ring them there.
4. You press Call. The AI comes into the room and makes its first lines, then their WhatsApp rings.
5. They pick up, and it is the call you know: the AI says what it is, asks if they can talk, and you join. If you don't, it chats and you get a recap.

A no there is a no here. We never ask that number again, in no space, also if the person is deleted and added again. Only they can change it, in WhatsApp's own settings for our number.

## Meta's rule about AI

Since 15 January 2026 its Business Solution Terms bar "AI Providers" from the platform when an AI is the **main** thing offered, and not only "incidental or ancillary". Meta decides that alone ([TechCrunch](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform), read). General assistants are meant; support, reminders and bookings by an AI stay allowed.

- **For us:** the app connects two people, and the AI opens the call. That is a fair reading of "ancillary".
- **Against us:** when you don't join, the AI keeps them company for up to ten minutes. That part looks like what the rule bars.
- **So:** describe the app to Meta as what it is, a way to ring family, and ask in writing before a real family depends on it. Meta can close the number at any time. **Not confirmed:** how Meta sees an app like ours, and whether the rule is applied to calls as it is to chats.

## What the owner has to do

### First, with Meta's test number

Read on Meta's own pages on 1 January 2027 ([calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling), [questions](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/faq/), [testing](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/sandbox), [limits](https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits)):

- **A public test number can make calls without the limit of 2,000,** so without a verified business. Calling is off on it at first and has to be switched on in its call settings. Not confirmed: whether LiveKit's connector works with such a number.
- "Business verification is not a requirement for calling, nor is it required for messaging." But a real number needs a limit of 2,000 people a day, a new business starts at 250, and being verified is the plain way up. The other one is 2,000 delivered messages in 30 days, which we will never send.
- India isn't among the countries without calls that a business starts: USA, Canada, Egypt, Vietnam, Nigeria.
- AI that speaks on calls is allowed in general, with "restrictions in AI use cases" in the Business Solution Terms.

To begin: a business account at business.facebook.com, then at developers.facebook.com an app of the kind "Business" with the product WhatsApp. Its "Get started" gives the test number.

**Being verified,** from guides of others, because Meta's own help page didn't open: in business.facebook.com, Settings, **Security Centre**, **Start verification**. Only somebody with full control of the business account can. It asks for the legal name, address, phone and website exactly as on the papers, and for a code by email, phone or the website's domain. Papers named for India: GST or Udyam certificate, certificate of incorporation, and a bank statement or a bill for the address. Up to 14 working days.

### At Meta

1. A business account (Meta Business Suite) with the business **verified**.
2. At developers.facebook.com an app of the kind "Business", with the product WhatsApp.
3. A number of its own for it, one that isn't used in the WhatsApp app. An Indian one is fine: calls that a business starts are blocked only for numbers from the USA, Canada, Egypt, Vietnam and Nigeria (read; one source adds Türkiye). It is worth asking whether your number at Vobiz can be used, because it has to receive a code once.
4. A way to pay. Calls that a business starts are billed in steps of six seconds, at the price for the country of whoever is rung (read). **Not confirmed:** the price for India.
5. A **messaging limit of at least 2,000** a day. Calling can't be switched on below that (read). A new number starts lower and grows with use, so this can take weeks.
6. Switch on calling for the number, in its settings.
7. The message that asks (next part). Wait until it is approved.
8. A lasting token: a system user of the business, with the rights `whatsapp_business_messaging` and `whatsapp_business_management`. The one that the page shows first ends after a day.
9. The webhook, in the app under WhatsApp, Configuration:
   - Address: `https://<your site>/api/whatsapp/webhook`
   - Verify token: a long word that you make up, the same as `WHATSAPP_VERIFY`.
   - Subscribe to the fields **`messages`** and **`calls`**. Without `calls` no call ever connects.
   - One app has one address. A second copy of our app, such as staging, needs its own app at Meta.

### The message that asks

A template of the kind **call permission request**. Its category is Marketing and it needs a text (read). Name it as you like and put the name into `WHATSAPP_TEMPLATE`. `{{1}}` is your first name. Make it in every language that you need, under the same name: where one is missing, they get the English one. Meta had no Odia when we read its list, so there it is always English.

| Code | Text |
|---|---|
| `en` | Hello! {{1}} would like to talk to you through Elefonto. May it ring you on WhatsApp? An AI speaks first, then the two of you talk. If that can't happen, the AI chats with you and passes on a short summary. If you don't want this, just say no here. |
| `hi` | नमस्ते! {{1}} की तरफ़ से एलेफ़ोंटो आपको WhatsApp पर कॉल करना चाहता है। शुरू में एक AI बोलेगी, फिर आप दोनों बात करेंगे। बात न हो पाए, तो AI आपसे बात करेगी और उसका छोटा सार आगे पहुँचाएगी। यह नहीं चाहिए, तो यहीं मना कर दीजिए। |
| `bn` | নমস্কার! {{1}}-এর তরফ থেকে এলেফোন্টো আপনাকে WhatsApp-এ কল করতে চায়। শুরুতে একটা AI কথা বলবে, তারপর আপনারা দুজন কথা বলবেন। তা না হলে AI আপনার সঙ্গে গল্প করবে আর তার ছোট একটা সারাংশ জানিয়ে দেবে। এটা না চাইলে এখানেই না বলে দিন। |
| `ta` | வணக்கம்! {{1}} சார்பா எலெஃபோன்டோ உங்களை WhatsApp-ல கூப்பிடலாமா? முதல்ல ஒரு AI பேசும், அப்புறம் நீங்க ரெண்டு பேரும் பேசலாம். அது முடியலன்னா AI உங்ககூட பேசிட்டு, அதோட சின்ன சுருக்கத்தைச் சொல்லும். இது வேண்டாம்னா இங்கேயே மறுத்துடுங்க. |
| `te` | నమస్కారం! {{1}} తరఫున ఎలెఫోంటో మీకు WhatsApp లో కాల్ చేయవచ్చా? మొదట ఒక AI మాట్లాడుతుంది, తర్వాత మీరిద్దరూ మాట్లాడతారు. అది కుదరకపోతే AI మీతో మాట్లాడి, చిన్న సారాంశం అందిస్తుంది. ఇది వద్దనుకుంటే ఇక్కడే వద్దని చెప్పండి. |
| `kn` | ನಮಸ್ಕಾರ! {{1}} ಕಡೆಯಿಂದ ಎಲೆಫೋಂಟೋ ನಿಮಗೆ WhatsApp ನಲ್ಲಿ ಕರೆ ಮಾಡಬಹುದಾ? ಮೊದಲು ಒಂದು AI ಮಾತಾಡುತ್ತದೆ, ಆಮೇಲೆ ನೀವಿಬ್ಬರೂ ಮಾತಾಡುತ್ತೀರಿ. ಅದು ಆಗದಿದ್ದರೆ AI ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡಿ, ಚಿಕ್ಕ ಸಾರಾಂಶ ತಲುಪಿಸುತ್ತದೆ. ಇದು ಬೇಡವಾದರೆ ಇಲ್ಲೇ ಬೇಡ ಎಂದು ಹೇಳಿ. |
| `ml` | നമസ്കാരം! {{1}} പറഞ്ഞിട്ട് എലെഫോന്റോ നിങ്ങളെ WhatsApp-ൽ വിളിച്ചോട്ടെ? ആദ്യം ഒരു AI സംസാരിക്കും, പിന്നെ നിങ്ങൾ രണ്ടുപേരും സംസാരിക്കും. അതു പറ്റിയില്ലെങ്കിൽ AI നിങ്ങളോട് സംസാരിച്ച് ഒരു ചെറിയ ചുരുക്കം അറിയിക്കും. ഇതു വേണ്ടെങ്കിൽ ഇവിടെത്തന്നെ വേണ്ടെന്ന് പറയാം. |
| `mr` | नमस्कार! {{1}} यांच्या वतीने एलिफोंटो तुम्हाला WhatsApp वर कॉल करू इच्छितो. सुरुवातीला एक AI बोलेल, मग तुम्ही दोघं बोलाल. ते जमलं नाही, तर AI तुमच्याशी बोलेल आणि त्याचा छोटा सारांश पोहोचवेल. हे नको असेल, तर इथेच नाही म्हणा. |
| `gu` | નમસ્તે! {{1}} તરફથી એલેફોન્ટો તમને WhatsApp પર કૉલ કરવા માગે છે. શરૂઆતમાં એક AI બોલશે, પછી તમે બંને વાત કરશો. એ ન થઈ શકે, તો AI તમારી સાથે વાત કરશે અને એનો ટૂંકો સાર પહોંચાડશે. આ ન જોઈતું હોય, તો અહીં જ ના પાડી દેજો. |
| `pa` | ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ! {{1}} ਵੱਲੋਂ ਏਲੇਫ਼ੋਂਟੋ ਤੁਹਾਨੂੰ WhatsApp ਉੱਤੇ ਕਾਲ ਕਰਨਾ ਚਾਹੁੰਦਾ ਹੈ। ਸ਼ੁਰੂ ਵਿੱਚ ਇੱਕ AI ਬੋਲੇਗੀ, ਫਿਰ ਤੁਸੀਂ ਦੋਵੇਂ ਗੱਲ ਕਰੋਗੇ। ਇਹ ਨਾ ਹੋ ਸਕੇ, ਤਾਂ AI ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰੇਗੀ ਅਤੇ ਉਸਦਾ ਛੋਟਾ ਸਾਰ ਪਹੁੰਚਾਏਗੀ। ਇਹ ਨਾ ਚਾਹੀਦਾ ਹੋਵੇ, ਤਾਂ ਇੱਥੇ ਹੀ ਨਾਂਹ ਕਰ ਦਿਓ। |

Written by hand, but by nobody who grew up with each of them. **Let somebody who speaks the language read it before you send it in.** Leave the wording about the AI and the summary: they have to know both before they allow it.

Set an automatic reply on that number too, in Meta's settings: "Nobody reads this number. In an emergency call 112." People may write there. We keep none of it. Our word lists look for a stop, which pauses our calls until you have asked them, and for a call for help, of which you get a notification. They miss some of both.

### At LiveKit

1. Ask support to switch on the **WhatsApp connector** for the project, and what it costs. It is a beta in their cloud only (read).
2. Settings, Webhooks: add `https://<your site>/api/livekit`, signed with the same API key that the app uses. LiveKit says there when somebody left a room, and that is how we learn how long the two talked. Delivery isn't guaranteed (read), and people report that only the first of several addresses gets the messages. If one is missing, only the time with the AI is counted.

### On our side

1. The migration `20261230120000_whatsapp.sql`.
2. On the API **and the worker**: `WHATSAPP=1`, `WHATSAPP_NUMBER_ID` (Meta's ID of the number, not the number), `WHATSAPP_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY`, `WHATSAPP_TEMPLATE`, and `WORDS_KEY`. The worker needs them to hang up.
3. **First only your own phone.** Allow it, and look at five things: does the AI start after you pick up and not before, is its first sentence whole, does hanging up on either side end the other, does "stop calling me" work, and what stands in the logs. No number may be there.

## Confirmed or not

| What | How sure |
|---|---|
| We may ask once in 24 hours and twice in 7 days. A call that connects sets that back | Read in several places, also as Meta's own words. We count by ourselves and never set it back |
| "For a time" is 7 days | Read in several places. We use the end that Meta sends |
| After two calls in a row that nobody picks up, WhatsApp asks them whether they still want them. After four it takes the yes back | Read. We take that as "over", not as a no, so they may be asked again |
| The answer comes as `interactive.call_permission_reply` with `response`, `is_permanent`, `expiration_timestamp`, `response_source`, and `context.id` of our message | Read, in extracts of Meta's reference. Their number may be missing in it, so we find them by the message |
| Whether a no to a second request also ends an earlier yes for ever at Meta | **Not confirmed.** Here it does |
| Which parts the template needs when it is sent | **Not confirmed.** We send the text's one parameter and nothing for the buttons |
| That code 132001 means "not approved in this language" | **Not confirmed that day**, from memory |
| Meta sends its half of the connection (SDP) in a message `connect` under `calls`, then `RINGING`, `ACCEPTED` or `REJECTED` under `statuses`, then `terminate` | Read |
| `ACCEPTED` means that they picked up | Read, as Meta's own words. One guide says it can come after the sound is there |
| `biz_opaque_callback_data` comes back in each of them | **Not confirmed.** If it is missing, we find the call by WhatsApp's own ID |
| When LiveKit puts them into the room, and whether something there says that they picked up | **Not confirmed**, and nothing in the installed packages says so. We don't rely on it |
| That taking them out of the room, or closing it, hangs up their phone | **Not confirmed.** We always tell the connector to hang up as well |
| The form of the number (we send `+91…`), and of the version (`26.0`) | The version: read. The number: **not confirmed** for LiveKit |
| `destination_country` "in" keeps LiveKit's part of the call in India | Read for ordinary calls. **Not confirmed** for WhatsApp, or for all of the call |

## How we know that they picked up

For an ordinary phone LiveKit writes it on whoever is in the room. For WhatsApp we found no such promise. LiveKit can hold a request open until "the call is answered and audio starts" (`wait_until_answered`), but people report that the same flag came too early on ordinary calls, and the AI would then talk to a phone that still rings. The words about being an AI would be lost.

So only Meta's own `ACCEPTED` counts, and they have to be in the room as well. Our server writes it down, and the worker looks every 0.4 seconds. What can go wrong, and what then happens:

- **It comes late:** they hear nothing for that long.
- **It never comes:** the AI never speaks, and the call ends after 50 seconds. That is unlikely without everything else failing too: it comes over the same subscription as the connection itself.
- **The messages come in another order, or twice:** a late "it rings" never undoes that they picked up.

## Where things are

| Part | File |
|---|---|
| All that depends on Meta's and the connector's form | `backend/src/elefonto/whatsapp.py` |
| When we may ask and ring | `core/whatsapp.py`, `core/dial.py` |
| The routes, and what Meta tells us | `api/whatsapp.py` |
| The call | `api/dial.py`, `worker/by_phone.py` |
| Tests, with the stand-ins | `backend/tests/test_whatsapp.py` |

**What is kept:** under a keyed hash of the number, what they answered and the last two times we asked. WhatsApp's IDs have the number inside them, so of a message there is only a hash, and of a call a hash and the ID locked with your key. Meta and LiveKit get the number, and Meta your first name.

## Sources

- Meta: [permissions](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/user-call-permissions/), [calls that a business starts](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/business-initiated-calls), [the reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/reference)
- LiveKit: [WhatsApp](https://docs.livekit.io/telephony/connectors/whatsapp/), [the connector's requests](https://docs.livekit.io/reference/telephony/connectors-api/), [webhooks](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events.md), [an early "answered"](https://community.livekit.io/t/outbound-call-waitforparticipant-doesnt-wait-for-the-participant-to-answer-the-call/2025)
- Limits and countries: [CM.com](https://knowledgecenter.cm.com/knowledge-center/communications-platform/voice/whatsapp-business-calling), [Infobip](https://www.infobip.com/docs/whatsapp/whatsapp-business-calling/business-initiated-calling), [Dualhook](https://dualhook.com/docs/calling-permissions), [Wasync](https://wasync.app/whatsapp-calling-api)
