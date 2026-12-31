import type { Metadata } from "next";
import Link from "next/link";
import { Back } from "@/components/back";
import { Home } from "@/components/home";
import { Footer } from "@/components/footer";
import { en } from "@/lib/words/en";
import app from "../../../app.config.json";
import { Promises } from "./promises";

export const metadata: Metadata = {
  title: "Privacy",
  description: `What ${app.name} keeps, for how long, who handles it and how to delete it.`,
  alternates: { canonical: "/privacy" },
};

// Check the code before changing a line here: each one describes what it does.

const KEPT: [string, string][] = [
  ["About you", "The name you type, the language of your screens, and how far you got in setup."],
  [
    "About the people you add",
    "Name, relation, time zone, the language of their calls, their age group, whether to speak slower, wait longer or translate, how often you’d like to talk, the days, times and dates that suit them or that you want to avoid, when you last talked, and when they agreed to calls.",
  ],
  [
    "What they decided",
    "Whether they asked for calls to stop, and whether they said no to the mood note. For some people also when they were told about that note.",
  ],
  [
    "About each call",
    "When it was and how it ended. If they were busy, the better time they gave, in their own words.",
  ],
  [
    `After a chat with ${app.name} AI`,
    `Short notes, a mood with its reason, a question to ask next and a time to call. Some notes are only for ${app.name} AI, such as a subject they’d rather avoid, and you don’t see those. You can delete a single note, or a whole recap, on that person’s page.`,
  ],
  [
    `If ${app.name} AI remembers someone for longer, where the app lets you`,
    `Only with an account, only of adults, and only once that person has said yes to a message that speaks of it. Up to 25 single lines about them, such as a name or a plan. Each is a note from a recap that you already have, or what you wrote in its place. AI models choose which notes last, and whether a new one takes the place of an old one. Nothing about health, mood, money, a quarrel, religion or politics is meant to last. When the models are unsure it doesn’t, but they can miss something. The lines are locked with a key of your own that the app holds. You see all of them on that person’s page, and can correct or delete them. ${app.name} AI gets them on later calls. The person can have them deleted on the page of any call by link, and then it remembers nothing new until they allow it. You aren’t told. What they’d rather not talk about stays, so that it isn’t brought up. Your recaps stay too.`,
  ],
  [
    `The words of your chats with ${app.name} AI, until you switch it off`,
    `Off without an account. In a new account it’s on, for 30 days (or a year, or until you delete it: you choose in Settings). It begins once the app has told you, in setup or on Today, and you can switch it off there or in Settings. An account that was there before this began keeps what it had. While it’s on, what someone says to ${app.name} AI, and what the AI answers, is kept as text: on a call you make, on a practice call, and when the AI answers for you in the app. Never the sound, never a call between two people, never a call that is translated, never with someone under 18, and nothing from a call with a stop request or an emergency. They are told before the chat and can say no. AI models look at every line first. What they ask to keep private is left out, and so is any line the models are unsure of. The text is locked with a key of your own. The app holds that key, because it has to open the text for you, so we don’t say that only you could read it. Our team doesn’t. After that no AI reads it: not on a later call, not for a question and not for This month. You can search it, download it and delete it.`,
  ],
  [
    "If someone says no to that",
    "That they said no, when they did, and when they last had their words deleted. You aren’t told.",
  ],
  [
    "Questions made from your recaps",
    `Where the app makes them: questions for you to ask someone, in the languages you read them in, and when you used one. Sarvam’s model writes them from up to eight notes in your recaps, from what you let ${app.name} AI bring up, and from what the person is to you. Your names are taken out first. Nobody sees the questions but you.`,
  ],
  [
    "What you plan and what you keep",
    `Your reminders, with their day, time, time zone and note. The lines you choose to remember about someone, the text of a letter you photograph, and the days you two talked. For This month, which lines were picked and their title. The app shows these only to you. ${app.name} AI may say something you kept to them on a call. The box for that is already ticked when you save a line, and you can take the tick away, then or later. For a letter it’s off until you allow it, and then the AI gets only a short note that you approve. We keep the date it was brought up, so that it isn’t repeated.`,
  ],
  [
    "Your voice, if you record it",
    "The copy is saved at Sarvam. We keep its ID and the time you agreed. Someone who got a call from you can report the copy. Then it’s deleted, and we keep when that was and how often it happened.",
  ],
  [
    "If you send a message in your voice",
    "How messages in your voice speak of you, as a man or as a woman, only if you choose it, because we never guess it. Then what you wrote, what the voice says, their answer in words, and when each was sent, heard and answered. Not the sound. It’s made again each time they listen. The code in the link is held only in a scrambled form. After 7 days the link stops working. What you wrote and their answer stay in your space until you delete them, locked with a key of your own that the app holds. If you delete that voice or record it again, the links to its messages stop working, and nobody can hear them any more. The written words stay.",
  ],
  [
    "If you write to someone in the app, where it lets you",
    `Your text, their answer, and when each was sent, opened and answered. No AI reads, writes or translates your text. The page they open shows that one text, never a recap or anything else ${app.name} AI wrote. AI models check their answer first, for a call for help or a wish for no more calls, and write it down if they say it aloud. Not the sound. The code in the link is held only in a scrambled form. After 7 days the link stops working. Your text and the answer stay in your space until you delete them, one by one or the whole chat. They’re locked with a key of your own. The app holds that key, because it has to open them for you.`,
  ],
  [
    "If two people with accounts write to each other, where the app lets you",
    "Only once each of you has said yes to it. What you both write, who wrote it and when. Each of you has a copy, locked with a key of your own that the app holds. Your copy stays until you delete it, one text or the whole chat, and that never takes away the other’s. No AI reads these texts, and nobody checks them, so a call for help in one alerts no one. The one exception: the maker of this app reads a text that you or the other person sends along with a report. The other person gets a notification that says who wrote, never what. If it’s outside the hours they chose for their phone, there is none, and your text waits on their Today until their chat has shown it. We keep when that was, on their own copy only. You aren’t told whether they got it, were told of it or read it. Either of you can end the connection. Then neither can write to the other any more.",
  ],
  [
    "If you report a text that someone wrote to you",
    "The name and email address of you both, the reason you chose and the day. The maker of this app sees these. The text goes along only if you tick that, locked with a key of your own that the app holds, and nothing else from your chat does. The other person isn’t told. The maker may then deactivate their account. Once the maker closes the report, the text in it is deleted at once and the rest 90 days later, in the daily clean-up. It also goes when either of you deletes everything. If someone reports a text of yours, the maker sees the same about you.",
  ],
  [
    "If you share calls out in a week plan",
    "The group’s name and what you write about it, who of your people is in it, which of them make calls too and when they’re usually free. Your own free times are the hours in your Settings. Then a club’s training and match times, the changes you make, such as who is away until when, and the plan. When you use a plan, your own calls become reminders and the others’ calls show in your calendar. We contact none of them. A plan goes in the daily clean-up once it’s old, and the group stays until you delete it.",
  ],
  [
    "If someone you call uses the phone app",
    "Whether it’s an iPhone or an Android phone, the address that Apple or Google gives it for ringing, when it was paired and when it last rang. Their key to the app, and the code in the link you send them, are held only in a scrambled form. The code goes when it’s used or replaced, or in the daily clean-up once it has ended.",
  ],
  [
    "If you connect with someone who has an account too",
    "On your side, that you two are connected, that you said you are 18 or over, when you agreed, and whether the invite spoke of the mood note. Where the app lets you two write to each other, also whether the invite spoke of that, and when you said yes to it. An invite works once and for seven days, and we keep only a scrambled form of it. Each of you has your own space: neither sees the other’s notes, recaps, moods, calling hours, or what the other calls them. The invite shows your name. Once they accept, you’re told that they’re ready to talk: on Today, and as a notification if yours are on or you use our Android app. Either of you can end it, and then neither can call or write to the other any more.",
  ],
  [
    "When two accounts ring each other",
    `Both of you keep who it was, when, and whether you talked. No AI is in that call. If nobody answers and the caller chooses to talk to ${app.name}, the AI in this app, the notes, and if the caller is an adult how they seemed, go only to the one who was rung. The screen says so before the chat.`,
  ],
  [
    "If you choose when your phone may ring",
    "The hours for each day and your time zone, and whether it may ring at any hour when someone may need help. Someone who rings you at another time learns only that your phone won’t ring now.",
  ],
  [
    "If you use the phone app yourself",
    "Its kind, the address that Google or Apple gives it for ringing, and its key in a scrambled form. They go when you sign out there. If you choose people from your contacts, the app shows you the list on your phone. The list never leaves it. We get only the names of those you tick and add, never their numbers. That doesn’t let the app call them: they have to accept your invitation first.",
  ],
  [
    "If you let your family hear of long calls, where the app offers it",
    "Off until you switch it on, on your own Android phone, and choose who is told. Your phone then notices when you have been on a call for 20 minutes with someone who isn’t saved on it, also on WhatsApp if you allow that. It decides this by itself: the number, the name and which app it was never leave it, not even in a scrambled form, and nothing is listened to or recorded. For WhatsApp, Android lets the app read notifications. It looks only at the one that shows a call going on. We get a made-up number for the call, how long it has lasted and when it ends, and the people you chose are told once, and once more after 45 minutes. We keep that, whom we told, and whether you said that you’re fine. After a day nobody can see it any more, and the daily clean-up deletes it. We also keep whom you chose and a scrambled key of that phone, until you switch it off, sign out there or delete everything. Whom you chose no longer counts once either of you ends the connection.",
  ],
  [
    `If people can ring a phone number that ${app.name} AI answers`,
    `There are two such numbers. The first answers for the maker of this app, or for one other account that the maker has linked it to. The second is shared, as described next. For someone you add, a scrambled form of their number and its last four digits. The number itself is kept only if the app may ring their phone for you, as described below. For each call, when it was, whether it sounded like an emergency, whether they may have asked for calls to stop, and the same short notes, without a mood. You may get an alert while someone you saved is on the phone with ${app.name} AI. For that we keep who it is and when it began and ended, until the daily clean-up once it’s a day old. A call from a number you haven’t saved is kept with its last four digits, and deleted after 30 days. If a caller seems to need help, also when you were alerted and those four digits, for 30 days. If the number is linked to another account during a call, that account gets nothing of the call. Only a call for help in those minutes alerts both. With “Only my people” switched on, a call from a number that isn’t saved leaves nothing but a count of those turned away and the mark that its length was counted.`,
  ],
  [
    "If you share the second phone number",
    "It answers for the maker and for accounts that the maker has named, and only once you switch it on in Settings. It says your first name to anyone who rings from a number you have saved, or who fakes it. If several of you have saved the same number, the caller hears each first name and says who the call is for. Only that person gets the notes, but a call for help, or a wish for no more calls, counts for all of you. Of such a call we keep the same as on the first number. If nobody has saved the caller’s number, no message is taken, and we keep nothing of the call except the mark that its length was counted.",
  ],
  [
    "If the maker joins a call on the first phone number",
    `Join, on trial and only for the maker’s own number: the maker presses it on that alert, and we keep that with it. ${app.name} AI puts the caller through and leaves, and gets no words from then on. But Sarvam records that talk too, and keeps it for a day.`,
  ],
  [
    `If ${app.name} AI rings someone’s ordinary phone for you`,
    "This works only for the maker and the accounts that the maker has named, and only once that person has agreed to such calls. Someone with an account is asked for this apart from calls in the app, and isn’t rung outside the hours they chose. The app keeps when they agreed, when it rang and whether anyone picked up, when what was said was checked for a wish for no more calls, and the same short notes. You type the number once. The app keeps it, locked with a key of your own that the app holds, until that person says stop, you save another number for them, or you remove the number or the person. For each call it goes to Sarvam, which places the call. Sarvam records the call and keeps it for a day.",
  ],
  [
    `If ${app.name} AI rings someone at a time you set, where the app lets you`,
    `Only for the accounts that may have a phone rung, and only once that person has said yes to a message that speaks of all of this. The day, the time, how it went, and the words you approved, locked with the same key. The words go once the last of these calls is over, when that person says stop, or when you save another number for them. The number stays as described above. After the call you get the notes and, unless one of you doesn’t want it, how they seemed. What was said on these calls is kept as text, in English, without what they asked to keep private and never after a call for help or a stop. Different from your other chats, ${app.name} AI does read this text again: after two calls or more it writes up to three lines about what stands out, never about an illness. The call begins with who is calling: an AI, for you, and that it is recorded. That it is written down too stands in the message they said yes to, and they can say no to it on any call. Someone else who picks up hears that only if they ask. You can delete all of it on their page, and someone with an account can have it deleted too.`,
  ],
  [
    "If such a call at a set time is to bring you in, where the app lets you",
    `Only once that person has said yes to a message which says that the AI may put you two through to each other, and that the recording may go on. ${app.name} AI asks whether they’re free to talk with you now. During this call Sarvam sends the app what they just said, and what the AI had said before it, before each reply of the AI. An AI model reads it for whether they’re free, a wish for no more calls, a call for help, and whether someone else is speaking. The app doesn’t save it at that moment. It keeps when they said that they’re free, when you were told, when you pressed Talk now, when and how the call ended, how many answers they gave how many of them were read, and whether someone else had the phone last. If you come in, the AI leaves, and Sarvam may go on recording your talk, for a day as well. From what you two say to each other the app makes no notes. If Sarvam sends it words from that part, they are only checked for a call for help or a wish for no more calls, and dropped. Your own number is kept and used as described below.`,
  ],
  [
    "If you ring someone’s ordinary phone to talk to them, where the app lets you",
    `Only for the maker and the accounts that the maker has named, and only once that person has said yes to such calls, as described above. ${app.name} AI rings them, says that it’s an AI and that the call is recorded, and asks whether they can talk now. If they can, it puts them through to you and leaves. Sarvam records the call and keeps it for a day. That includes what you two say to each other after the AI has left. The app never fetches the recording. The app keeps when their phone rang, whether someone picked up, when you two were together, and when and how the call ended. If they left a message, you get the same short notes. If you want your own phone to ring for it, the app keeps your number too, locked with a key of your own that the app holds, until you remove it or delete everything. It goes to Sarvam for such a call. If their phone is rung on WhatsApp or through a line of our own instead, it’s like a call by link: nothing is recorded, and LiveKit gets their number to ring it.`,
  ],
  [
    "If you ask someone for calls on WhatsApp, where the app lets you",
    "When you asked, whether they allowed it, and until when. Meta, which runs WhatsApp, gets their number and our message to them, and carries the call.",
  ],
  [
    "If the app has a number for missed calls",
    "Nobody ever picks it up. If the call came from a number that you saved for someone, we keep whose number it was and when that was last, never the number itself. It goes when you put it away, once you two have talked, or in the daily clean-up once it’s two days old. We keep nothing of a call from any other number. The phone company that the number belongs to knows who rang.",
  ],
  [
    "If you buy minutes for calls to phones, where the app sells them",
    "Which plan it was, what was paid and when, the minutes you have left, and for each call with whom it was and how many minutes it took. You pay on a page of Razorpay, and we never see your card or bank details. The lines about payments, and about how long calls took, stay when you delete everything, because of the money. They then no longer say whose they were or with whom.",
  ],
  [
    "If you turn on notifications",
    "The address that your browser’s maker gives it for notifications, the two keys that lock them, and when you turned them on, for each browser. They go when you turn notifications off there, sign out or delete everything.",
  ],
  [
    "When something breaks, and how calls end",
    "The kind of failure and its time, such as “a recap”, for 90 days. The maker of this app sees how many there were, and how many calls ended in which way, only as numbers. Neither says whom it was about.",
  ],
  [
    "Family calls",
    "Off for now. If they’re switched on: one link brings up to 12 people into a call, and an AI hears everyone and translates. We keep which account made the link and for which of its groups, the first name it shows, the code in it in a scrambled form, how often the link was changed, when the call was made, and when the AI was last sent for. If someone is taken out, we also keep the random name they had in that call, so that they stay out. All of it goes when you end the call, or in the daily clean-up once it’s a day old. Never who else was in it, which languages they spoke, or a word of what was said. If it sounds as if someone needs help, everyone in the call is shown the number 112, and the one who made the link gets an alert with that person’s name. In your browser: the link and its key, for whoever made it, until the call is over. For whoever comes in, their name, their language and the key to their place, only in that tab and until it’s closed.",
  ],
  [
    "The made-up call that anyone can try",
    "Nothing. It runs in your browser, without the microphone and without an account. What you press there isn’t sent to anyone. Only its words and sounds are fetched from this site.",
  ],
  [
    "One cookie",
    "A random key that opens your space. The database holds only a scrambled form of it. If you close your space without an account, the key stays in this browser, so that you can open it again there until the space ends. While you sign in, a second one ties the sign-in to your browser. If you play the other side of a practice call from the phone app, one opens that call in your phone’s browser, for an hour. The app has no ads, and nothing in it follows you to other sites. The film on the front page comes from YouTube: see Google below.",
  ],
  [
    "Visits to the pages that are open to everyone",
    "Such as the front page, the made-up call and this page. Vercel, which runs this website, counts them for us: which page, when, from which site you came, your country, region and city as your internet address suggests them, and the kind of device and browser. It sets no cookie for this. To tell visitors apart it makes a code from the request, which it drops after 24 hours. The maker of this app sees how many there were. Never a page inside your space, a call, a message, an invite or a call for help, and never the code in a link.",
  ],
  [
    "Your Google account, if you sign in",
    "We keep an ID, to find your space, and the full name and email address of that account, until you delete everything or your space goes because nobody opens it. Your first name greets you and says who is calling, unless you typed another one. You can change it in setup. We also keep whether your account may use the phone line, when it was deactivated if it was, the last day you used the app, and the days on which we told or reminded you that unused spaces are deleted. The maker of this app sees a list of all accounts, with the name, the email address, the day each was made, and whether it may use the phone line. For each they also see the last day it was used, never a time, how many calls it started this month, and which daily limits it reached. The maker uses it to run the app: to say who may, whose the phone number is, and to see what each account costs. Nothing from inside your space is there: no person, note or message, and nothing about a single call. The one exception is a text that somebody sent along with a report. Supabase, which runs the sign-in, keeps the name, the email address and a link to your picture too.",
  ],
  [
    "How much you use, and what it costs",
    "For each day, how much your account used at Sarvam and LiveKit, and for what: such as seconds of speech, characters read aloud or minutes of a call, for a recap or a letter. Never what was said, whom you called or a time of day. What someone does on your call or with your message counts for you, never for them. The maker of this app sees these amounts for each account, with its name and email address, and what they cost, to know what the app costs. They’re deleted after 13 months, in the daily clean-up. When you delete everything, they stay in the sums without saying whose they were. So that no call to the phone number is counted twice, we keep a mark for each for about a week: a code made from the call’s ID, which can’t be turned back, with the time it was made. It has no number, no name and no length. If you haven’t signed in, they’re never kept as yours.",
  ],
  [
    "If the maker of this app changes something for your account",
    "Such as whether it may use the phone line, or when it’s deactivated. Then we keep what was changed, when, and the internal numbers of the accounts it was about, never a name or an email address. That line is deleted after a year, in the daily clean-up. Nobody can change it or delete it sooner, so it also stays when you delete everything. It then names nobody.",
  ],
  [
    "What you write to the maker of this app",
    "Your words, the version of the app, your language and when you sent it. The maker reads it with your name and email address, and can answer it. You find the answer at the same place in Settings, and we keep when you opened it. No AI reads or writes any of this. What you wrote before the page told you so is shown to them without your name or email address. All of it goes when you delete everything.",
  ],
  [
    "Two notes in your browser about your language",
    "One says which language to show the screens in next time, if that isn’t English. It stays after your space closes, until you choose English, delete everything or clear your browser’s data for this site. The other says only that a language is set here, by you or by opening the app, so that we don’t suggest one. It stays until you clear that data.",
  ],
  [
    "Notes in your browser about the tour",
    "That Today has offered to show you around, and the stop where you left the tour. They never leave your browser. They stay until you clear its data for this site; the stop goes when you finish the tour.",
  ],
  [
    "If you talk to the elephant",
    "This is about his round button at the bottom of the screen. From “I’m listening” until he is closed, your microphone is on, also while he speaks, and the screen says so. All that time its sound goes through LiveKit to Sarvam, so somebody else in the room can be heard too. He goes after five minutes at the latest, after about 25 seconds in which nobody speaks, when you leave the app or when a call rings. If you close him while your last words are still being checked for danger, that check goes on for a few seconds, with the microphone off. We keep neither the sound nor the words, yours or his: they stand on the screen only while he is open. He saves, changes or takes back a reminder at once if you ask for it, or leaves someone out for today, and you can undo that. He asks first before he deletes one, notes that you talked, sets one for the night or for the practice person, or opens the page of a call. If you switch his voice off in Settings, his answers stand only on the screen, and only your browser keeps a note of that. We save when a talk with him began and how much it used, as for everything here that has a daily limit.",
  ],
  [
    "If you told the elephant something before 30 December 2026",
    "Until then he took one sentence at a time. We counted how that went, added up for everyone together, without what was said or by whom. Those counts go after 90 days. If you then let the maker of this app read a sentence that he got wrong, it’s deleted after 30 days, in the daily clean-up. We didn’t save who sent it, so it also stays when you delete everything.",
  ],
];

const NEVER: string[] = [
  `Recordings of calls. The app switches recording off. The one exception is a call on an ordinary phone line: one to a phone number that ${app.name} AI answers, or one that the AI places. Sarvam records it and keeps it for a day, and the AI says at the start that it is recorded. The app never fetches that recording.`,
  `The words of a call, except those of your chats with ${app.name} AI while that is on. Otherwise they stay in memory during the call, and are dropped once the recap is written. After such a call on a phone line, Sarvam sends the app the words, and they are dropped in the same way. The one exception is a call at a time you set, as described above. If it’s to bring you in, Sarvam sends them during the call too.`,
  `What you say to each other on a call. What you write to each other is kept, as described above. ${app.name} AI leaves when you join. It stays to translate if you two speak different languages, unless you switched that off for someone. Then it says so, hears you both and can be sent away by either of you, but it writes no notes and no recap from that. On a family call with several languages it hears everyone, and nothing of that is kept either. If a made-up Mammi answers your practice call, an AI plays her, so it hears you too, and nothing of your talk with her is kept. Calls over an ordinary phone line are different, as described above: a caller put through from the maker’s phone number, and someone whose ordinary phone the AI rang for you, by a press or at a set time. Sarvam records those talks.`,
  `Anything they ask ${app.name} AI to keep private. AI models check for this, and if they can’t tell, the note or the line is left out.`,
  "Your voice recordings. They go to Sarvam to make the copy, or to write down what you said, and the app doesn’t save them.",
  "Contact files. If you choose one, it is read on your device and never uploaded. We keep only the people you then add, without their numbers. If you invite someone, WhatsApp can open with their number and your message. Our server never gets that number, and you send the invitation yourself.",
  "Where you are. If you are new here and your browser asks for none of our Indian languages, the state that your internet address points to is used to suggest a language, each time the front page needs to know. It’s never kept or logged. Only the count of visits described above has a rough place, and it doesn’t say whose visit it was.",
  "Memory cards. The picture is made in your browser, and only you can send it.",
  "Photos of letters. They go to Sarvam to be read, and the app saves only the text you approve. It refuses a page that looks medical, or like a bank or identity paper.",
];

const HANDLERS: [string, string, string][] = [
  [
    "Sarvam",
    `Its AI models hear the call, speak, chat, write the notes, look for what is private in the words you keep, translate, write down what you dictate and read the letters you photograph, so it receives the sound, the words, the photos, the names and earlier notes. If someone answers a text you sent, it gets the answer, but not your text. While you talk to the elephant, it gets the sound of your microphone, the names of your people, what they are to you, when you last talked, whether they can be called, and your reminders with their notes. It checks the words for danger, and for anything that could hurt someone. We keep neither the sound nor the words. If it becomes a reminder, we keep its day, time and note. It may keep them with no end date, and the app can’t delete them there. An open model that it runs, DeepSeek, picks the lines for This month. It gets only lines you can already see. It also makes and holds the copy of your voice, and speaks a message in it if you approve one. The week plan is made without it. If it has a box where you say a change in your own words, an agent at Sarvam reads what you send there. We put labels such as P1 in place of the names in the group, and take out phone numbers and links first. A name we don’t know stays in, so leave out anything private. The agent also gets the days, who calls whom, and the changes so far, all with labels. We don’t keep the sentence, and we ask Sarvam to delete that conversation when you use or drop the plan, or in the daily clean-up once it’s a day old. If people can ring a phone number that ${app.name} AI answers, Sarvam carries and holds those calls, so it knows the caller’s number too.`,
    "https://www.sarvam.ai/privacy-policy",
  ],
  [
    "LiveKit",
    "Carries the sound between browsers, and runs the program that holds the call, writes the recap and talks to you as the elephant. If family calls are switched on, it also gets the names that people type there.",
    "https://livekit.com/legal/privacy-policy",
  ],
  [
    "Supabase",
    "Holds the database, in Mumbai, and runs the sign-in with Google.",
    "https://supabase.com/privacy",
  ],
  [
    "Google",
    `If you sign in with it, it knows that you use this app. If you or someone you call has the phone app on Android, it passes on each ring: the name to show, the kind of ring, the call’s number, its language and when it ends. If you use the app yourself, it also passes on short lines for your screen: a name and what happened, such as “They’re on the phone with ${app.name} AI now”. If you turn on notifications, the maker of your browser delivers them (Google, Apple, Mozilla or Microsoft). They are locked, so it can’t read them. They hold only a name and what happened, such as “They rang you”. The film on the front page is at YouTube, which belongs to Google. Once you scroll to it, YouTube’s player loads and begins without sound. YouTube then sees your internet address, and it may keep something in your browser.`,
    "https://policies.google.com/privacy",
  ],
  [
    "Apple",
    "Only if you or someone you call has the phone app on an iPhone. It passes on each ring, with the same things.",
    "https://www.apple.com/legal/privacy/",
  ],
  [
    "Meta",
    "Only if you ask someone for calls on WhatsApp, or ring them there. It gets their number, our message and the sound of the call.",
    "https://www.whatsapp.com/legal/privacy-policy",
  ],
  [
    "Razorpay",
    "Only if you buy minutes for calls to phones. It takes the payment, so it gets what you type on its page. From us it gets the plan and its price, and no name or phone number.",
    "https://razorpay.com/privacy/",
  ],
  [
    "Vercel",
    "Runs this website, so what you type and record passes through it. Like any web host, it sees your internet address. It also counts visits to the pages that are open to everyone, as described above. When you open a private space without signing in, we keep a scrambled form of that address, so that one connection can’t use up everyone’s share of the day. It goes when you sign in, and otherwise in the daily clean-up: a day after each use, and with your space.",
    "https://vercel.com/legal/privacy-policy",
  ],
];

const link =
  "font-semibold underline underline-offset-4 focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-5">
      <h2 className="text-3xl font-semibold tracking-tight md:text-4xl">{title}</h2>
      {children}
    </section>
  );
}

export default function PrivacyPage() {
  return (
    <>
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-16 px-6 py-10 text-xl md:py-16">
      <header className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Home />
          <Back to="/">{app.name}</Back>
        </div>
        <h1 className="text-5xl leading-none font-semibold tracking-tight md:text-7xl">Privacy</h1>
        <div className="flex flex-col gap-2">
          <p className="text-3xl leading-tight font-semibold text-balance">
            An elephant can keep a secret.
          </p>
          <p>
            We never record what you two say to each other. Only if an ordinary phone is rung for your call, Sarvam
            may record it, as described below.
          </p>
        </div>
        <p className="text-2xl">
          What {app.name} keeps about you and the people you call, who else handles it, and how to
          delete it.
        </p>
        <Promises />
        <p>
          The most important to know: {app.name} AI runs at Sarvam, an Indian company, and it may keep what is
          said to the AI with no end date. So leave out what must never be kept, such as health
          details, passwords and bank matters. If you’re only looking around, use made-up names. The
          app is for adults and isn’t an emergency service. What you agree to is in the{" "}
          <Link href="/terms" className={link}>
            terms of use
          </Link>
          .
        </p>
        <p className="text-muted">Last changed on 30 December 2026.</p>
      </header>

      <Section title="If someone calls you with it">
        <p>
          You don’t need an account, and you didn’t choose this app. So this part is for you.
        </p>
        <ul className="flex list-disc flex-col gap-3 pl-6">
          <li>
            Someone you know added your name and a few details, and noted that you agreed to calls. In
            the phone app, you agree yourself.
          </li>
          <li>
            When you two talk, nobody listens, unless {app.name} AI stays to translate. It says so first, and you can send it away. When you
            talk to the AI, that person gets short notes and, if you’re an adult, how you seemed.
            Nothing is recorded, except on some calls over an ordinary phone line, as described below. Then the
            AI says so at the start.
          </li>
          <li>
            They may also keep the words of your chats with {app.name} AI. Then the call’s
            page says so before you talk, and so does the AI. Press “Don’t write it down”, or just
            tell the AI. You can still talk. It counts for later calls too, until you change it on
            that page, in the same browser. What you ask to keep private is left out anyway.
          </li>
          <li>
            To delete the words that were written down, open the link of any call from them and press
            “Delete what was written down”. All of it goes at once, not only that call. With an account
            of your own you find it in your Settings, for everyone who has something, also after you’re
            no longer connected. It goes with your account too. In the phone app, “Don’t write it
            down” is on the screen that rings, from version 0.4.1. This button isn’t there yet.
          </li>
          <li>
            If they write to you, the link opens that one text. An AI checks your answer, for a call
            for help or if you want no more calls. Then that person gets it, and it stays with them
            until they delete it. “Stop messages and calls” is on that page too, and ends both.
          </li>
          <li>
            On a call, you can ask {app.name} AI to keep something private, or say that your mood isn’t to
            be passed on. If you say “stop calling me”, the app doesn’t call you again. If you say it
            to the AI on a phone number, or if our checks were down and we aren’t sure, our calls to
            you stop until that person has asked you if you meant it.
          </li>
          <li>
            If the voice in the call was copied without permission, open the call’s link again within
            a week and press “Report a copied voice”. The copy is deleted at once. The phone app
            doesn’t have that button yet.
          </li>
          <li>
            To see, correct or delete anything else that is kept about you, ask the person who added
            you. They see most notes about you and can delete you with all of them. There is no page
            yet where you can do that yourself.
          </li>
        </ul>
      </Section>

      <Section title="What is kept">
        <dl className="flex flex-col gap-5">
          {KEPT.map(([name, text]) => (
            <div key={name}>
              <dt className="font-semibold">{name}</dt>
              <dd className="text-muted">{text}</dd>
            </div>
          ))}
        </dl>
      </Section>

      <Section title="What this app never keeps">
        <ul className="flex list-disc flex-col gap-3 pl-6">
          {NEVER.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </Section>

      <Section title="For how long">
        <p>
          Your space closes three days after you open it. It’s then deleted, with any copy of your
          voice, by a daily clean-up or when another visitor arrives. If you sign in with Google, it
          stays until you delete it, or until nobody has opened it for three months. Signing out only
          closes it in that browser.
        </p>
        <p>
          Those three months count only from the day on which the app told you about them, on Today or in
          setup. We remind you 15 and 7 days before, if notifications are on. We send no emails. Opening the
          app once keeps everything, and so does answering a call in the phone app. A space also stays while
          a call at a set time or a reminder is still to come, or while you have minutes that you paid for.
        </p>
        <p>
          Five things can last longer. Daily limits need a count of what is used, such as visits, calls,
          recordings, feedback and questions made from recaps. So the kind and time of each stays
          for 90 days, without your name. The AI voice’s fixed lines, some of
          which say your names, can stay on our servers’ temporary disks until those restart.
          If the maker of this app changed something for your account, a line with its internal number
          stays for a year. How much was used stays for 13 months, without saying by whom. A sentence
          for the elephant that you let the maker read before 30 December 2026 stays for 30 days, without
          saying who sent it.
        </p>
      </Section>

      <Section title="Who handles it">
        <ul className="flex flex-col gap-5">
          {HANDLERS.map(([name, text, policy]) => (
            <li key={name}>
              <a href={policy} className={link}>
                {name}
              </a>
              <p className="text-muted">{text}</p>
            </li>
          ))}
        </ul>
        <p>
          We don’t know how long each company keeps what passes through it. The links go to their
          own privacy pages.
        </p>
      </Section>

      <Section title="How to delete it">
        <ul className="flex list-disc flex-col gap-3 pl-6">
          <li>
            <b className="font-semibold">Everything:</b> it’s the last thing in{" "}
            <Link href="/settings" className={link}>
              Settings
            </Link>
            , “Delete everything about me”. Your voices are deleted at Sarvam too, and so is
            your sign-in at Supabase. This browser forgets which language you chose. What you wrote
            to someone with an account of their own stays in their copy.
          </li>
          <li>
            <b className="font-semibold">The words of your chats:</b> in Settings, under “Keep the
            words of chats”. When their time is up, the daily clean-up deletes them.
          </li>
          <li>
            <b className="font-semibold">One note or one recap:</b> on that person’s page, at the end of the
            recap. What was made from a note goes too: the question, a line that {app.name} AI remembers,
            and the mood if that note was its only reason. With a whole recap, what was said on that call
            goes as well, if it was written down. That there was a call stays. So does what they’d rather
            not talk about, so that it isn’t brought up, and anything you kept yourself.
          </li>
          <li>
            <b className="font-semibold">One voice:</b> delete it in My voice.
          </li>
          <li>
            <b className="font-semibold">Messages and answers:</b> on that person’s page, one by one
            or the whole chat. Someone with an account of their own keeps their copy.
          </li>
          <li>
            <b className="font-semibold">One person:</b> open them in People and delete them. Their
            calls, moods, notes, messages, the words of your chats, reminders, what you kept about them and their paired phone go too.
          </li>
        </ul>
        <p>
          One thing stays after you delete a person. If they said “stop calling me” and you had
          saved their phone number, the app keeps a scrambled form of that number, without a name,
          until your space goes. If you add someone with the same number again, the app still won’t
          call them.
          If you delete your account, everyone you were connected with is disconnected from you.
        </p>
      </Section>

      <Section title="Questions">
        <p>
          Write to the maker of this app:{" "}
          <a href={`mailto:${app.contact}`} className={link}>
            {app.contact}
          </a>
        </p>
      </Section>
    </main>
    <Footer words={en} />
    </>
  );
}
