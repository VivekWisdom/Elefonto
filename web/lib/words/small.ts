import type { Language } from "../languages.ts";

type Small = { loading: string; today: string; calendar: string; people: string; settings: string };

/** The few words that show before a language has been fetched: the tabs, and "Loading". */
export const SMALL: Record<Language, Small> = {
  en: { loading: "Loading…", today: "Today", calendar: "Calendar", people: "Circles", settings: "Settings" },
  hi: { loading: "खुल रहा है…", today: "आज", calendar: "कैलेंडर", people: "सर्कल", settings: "सेटिंग" },
  bn: { loading: "একটু অপেক্ষা করুন…", today: "আজ", calendar: "ক্যালেন্ডার", people: "সার্কেল", settings: "সেটিংস" },
  ta: { loading: "திறக்குது…", today: "இன்று", calendar: "காலண்டர்", people: "வட்டங்கள்", settings: "செட்டிங்" },
  te: { loading: "తెరుచుకుంటోంది…", today: "ఈరోజు", calendar: "క్యాలెండర్", people: "సర్కిల్స్", settings: "సెట్టింగ్స్" },
  kn: { loading: "ತೆರೆಯುತ್ತಿದೆ…", today: "ಇಂದು", calendar: "ಕ್ಯಾಲೆಂಡರ್", people: "ಬಳಗ", settings: "ಸೆಟ್ಟಿಂಗ್ಸ್" },
  ml: { loading: "തുറക്കുന്നു…", today: "ഇന്ന്", calendar: "കലണ്ടർ", people: "കൂട്ടങ്ങൾ", settings: "സെറ്റിംഗ്സ്" },
  mr: { loading: "उघडत आहे…", today: "आज", calendar: "कॅलेंडर", people: "गोतावळा", settings: "सेटिंग" },
  gu: { loading: "ખૂલી રહ્યું છે…", today: "આજે", calendar: "કૅલેન્ડર", people: "સર્કલ", settings: "સેટિંગ" },
  pa: { loading: "ਖੁੱਲ੍ਹ ਰਿਹਾ ਹੈ…", today: "ਅੱਜ", calendar: "ਕੈਲੰਡਰ", people: "ਸਰਕਲ", settings: "ਸੈਟਿੰਗ" },
  od: { loading: "ଖୋଲୁଛି…", today: "ଆଜି", calendar: "କ୍ୟାଲେଣ୍ଡର", people: "ସର୍କଲ", settings: "ସେଟିଂ" },
};
